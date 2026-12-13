"""Two fail-closed policies over terraform show -json. No plan values printed.
Read a PRIVATE JSON file; preserve only policy decisions. Never attach the input.
"""
import argparse,ipaddress,json,sys
def check_legacy(plan):
    resources=plan.get('resource_changes',[])
    ssh=True;db=True;seen=False
    for r in resources:
        if r.get('type')!='cloudstack_security_group_rule':continue
        if r.get('change',{}).get('actions')==['delete']:continue
        seen=True;change=r['change'];v=change.get('after') or {};rules=v.get('rule')
        def security_unknown(x):
            if x is True:return True
            if isinstance(x,list):return any(security_unknown(v) for v in x)
            if isinstance(x,dict):return any(security_unknown(v) for k,v in x.items() if k in {'rule','traffic_type','protocol','ports','cidr_list','user_security_group_list'})
            return False
        if security_unknown(change.get('after_unknown',{})):
            ssh=db=False;continue
        if not isinstance(rules,list) or not rules: ssh=db=False;continue
        for rule in rules:
            if rule.get('traffic_type','ingress') is None:ssh=db=False;continue
            if rule.get('traffic_type','ingress')!='ingress':continue
            ports=rule.get('ports')
            if not ports:ssh=db=False;continue
            def covers(n):
                for p in ports:
                    try:
                        bounds=[int(x) for x in str(p).split('-')]
                        if (len(bounds)==1 and bounds[0]==n) or (len(bounds)==2 and bounds[0]<=n<=bounds[1]):return True
                    except ValueError:return True
                return False
            if covers(22):
                cidrs=rule.get('cidr_list') or []
                try:ssh=ssh and bool(cidrs) and all(ipaddress.ip_network(c).version==4 and ipaddress.ip_network(c).prefixlen>=24 for c in cidrs)
                except (ValueError,TypeError):ssh=False
            if covers(5432):
                # SG names/references may still be unknown: fail closed until all source names are known.
                db=db and not rule.get('cidr_list') and bool(rule.get('user_security_group_list'))
    return {'P1_ssh_narrow_sources':bool(seen and ssh),'P2_db_role_sources':bool(seen and db)}

def host_config(text,plan=None,node=None):
    import base64
    from email import policy
    from email.parser import Parser
    import yaml
    import hashlib, re
    from pathlib import Path
    if isinstance(text,str) and re.fullmatch(r"[0-9a-fA-F]{40}", text):
        private=(Path(__file__).resolve().parents[1]/"local-private/T04").resolve()
        paths=[Path(plan["variables"][k]["value"]) for k in
            ("bootstrap_user_data_file","bootstrap_receipt_file")]
        if not all(p.is_absolute() and p.resolve().is_relative_to(private) for p in paths):
            raise ValueError("Bootstrap evidence must remain in project private storage")
        raw=paths[0].read_bytes()
        receipt=json.loads(paths[1].read_text(encoding="utf-8-sig"))
        digest=hashlib.sha256(raw).hexdigest()
        gates=[r["change"]["after"]["input"] for r in plan.get("resource_changes",[])
            if r.get("type")=="terraform_data" and r.get("name")=="bootstrap_gate"]
        if (len(gates)!=1 or gates[0].get("userdata_sha256")!=digest or
            receipt.get("userdata_sha256")!=digest or
            receipt.get("template_id")!=plan["variables"]["template_id"]["value"] or
            receipt.get("scope")!=plan["variables"]["bootstrap_scope"]["value"]):
            raise ValueError("Bootstrap receipt does not match the actual plan")
        tags=node["change"]["after"].get("tags",{})
        name=node.get("index")
        roles={"pilot1":"pilot","edge1":"edge","db1":"db","db2":"db","ops1":"ops",
            "app1":"app","app2":"app","app3":"app"}
        if name not in roles or tags.get("node")!=name or tags.get("role")!=roles[name]:
            raise ValueError("Unknown node or role substitution")
        rendered=raw.decode("utf-8").replace("__VB_NODE__",name).replace("__VB_ROLE__",roles[name])
        if hashlib.sha1(rendered.encode("utf-8")).hexdigest()!=text.lower():
            raise ValueError("Rendered bootstrap does not match provider plan hash")
        text=rendered
    if not isinstance(text,str): raise ValueError("Unknown bootstrap")
    if not (text.startswith("#cloud-config") or "MIME-Version:" in text):
        text=base64.b64decode(text,validate=True).decode()
    if "MIME-Version:" in text:
        parts=Parser(policy=policy.default).parsestr(text).walk()
        configs=[p.get_content() for p in parts if p.get_content_type()=="text/cloud-config"]
        if len(configs)!=1: raise ValueError("Missing unique security overlay")
        text=configs[0]
    cfg=yaml.safe_load(text)
    if not isinstance(cfg,dict): raise ValueError("Invalid cloud-config")
    return cfg

def check_host(plan):
    changes=plan.get("resource_changes",[])
    contracts=[r.get("change",{}).get("after",{}).get("input",{}) for r in changes
        if r.get("type")=="terraform_data" and r.get("name")=="security_contract"]
    nodes=[r for r in changes if r.get("type")=="cloudstack_instance" and r.get("change",{}).get("actions")!=["delete"]]
    result={"P1_ssh_narrow_sources":False,"P2_db_role_sources":False,"P3_bootstrap_default_deny":False,"P4_no_SG_or_destruction":False}
    result["P4_no_SG_or_destruction"]=not any(r.get("type","").startswith("cloudstack_security_group") or "delete" in r.get("change",{}).get("actions",[]) for r in changes)
    if len(contracts)!=1 or not nodes:return result
    c=contracts[0]
    try:
        mode=c["deployment_mode"];sources=sorted(c["bootstrap_admin_cidrs"])
        result["P1_ssh_narrow_sources"]=mode in {"pilot","full"} and (mode=="pilot" or bool(sources)) and all(
            ipaddress.ip_network(x).version==4 and ipaddress.ip_network(x).prefixlen >= (32 if mode=="pilot" else 24) for x in sources)
        roles={k:set(v) for k,v in c["role_service_sources"].items()}
        result["P2_db_role_sources"]=roles=={"app":{"edge","ops"},"db":{"app","db","ops"},"ops":{"app"},"edge":{"client"}}
        good=c["default_input_policy"]=="drop" and c["enforcement"]=="host_nftables" and c["service_ingress_during_boot"] is False and c["ipv6_service_ingress"] is False
        if mode=="pilot":good=good and len(nodes)==1 and not any(r.get("type")=="cloudstack_disk" for r in changes)
        for r in nodes:
            v=r["change"]["after"];cfg=host_config(v.get("user_data"),plan,r)
            files={f["path"]:f["content"] for f in cfg.get("write_files",[]) if isinstance(f,dict)}
            fw=files.get("/etc/virtualbank/firewall.nft","")
            users=[u for u in cfg.get("users",[]) if isinstance(u,dict) and u.get("name")=="vbadmin"]
            good=good and cfg.get("ssh_pwauth") is False and cfg.get("disable_root") is True and len(users)==1 and bool(users[0].get("ssh_authorized_keys")) and users[0].get("lock_passwd") is True
            good=good and "policy drop;" in fw and "tcp dport 5432 accept" not in fw and "tcp dport 443 accept" not in fw
            actual=sorted(__import__("re").findall(r"ip saddr ([0-9./]+) tcp dport 22 accept",fw))
            good=good and actual==sources and all("tcp dport 22" not in line or "ip saddr " in line for line in fw.splitlines())
            good=good and "/usr/local/sbin/vb-apply-firewall" in files and "/etc/systemd/system/virtualbank-firewall.service" in files
            good=good and ["/usr/local/sbin/vb-bootstrap-finalize"] in cfg.get("runcmd",[])
            good=good and not v.get("security_group_ids") and not v.get("security_group_names") and not v.get("keypair")
        result["P3_bootstrap_default_deny"]=bool(good)
        result["P4_no_SG_or_destruction"]=not any(r.get("type","").startswith("cloudstack_security_group") or "delete" in r.get("change",{}).get("actions",[]) for r in changes)
    except (KeyError,ValueError,TypeError,IndexError):pass
    return result

def check(plan):
    if any(r.get("type")=="terraform_data" and r.get("name")=="security_contract" for r in plan.get("resource_changes",[])):
        return check_host(plan)
    return check_legacy(plan)

def summary(plan):
    counts={}
    for r in plan.get('resource_changes',[]):
        a='/'.join(r.get('change',{}).get('actions',[]));k=r.get('type','unknown')+':'+a
        counts[k]=counts.get(k,0)+1
    bootstrap=[r.get('change',{}).get('after',{}).get('input',{}) for r in plan.get('resource_changes',[]) if r.get('type')=='terraform_data' and r.get('name')=='bootstrap_gate']
    provenance=[{k:b.get(k) for k in ['bootstrap_strategy','original_preserved','linked_userdata_overridden','runtime_verified']} for b in bootstrap]
    return {'bootstrap_provenance':provenance,'validation_scope':'STATIC_PLAN_ONLY_RUNTIME_NOT_VERIFIED','resource_action_counts':counts,'policies':check(plan),'contains_destroy_or_replace':any('delete' in r.get('change',{}).get('actions',[]) for r in plan.get('resource_changes',[])),'status':'REVIEW_REQUIRED','raw_values_included':False}
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--input',required=True);a.add_argument('--output',required=True);v=a.parse_args()
    try:r=summary(json.load(open(v.input,encoding='utf-8-sig')))
    except Exception:print('Invalid private plan JSON; no values printed.',file=sys.stderr);sys.exit(1)
    with open(v.output,'w',encoding='utf-8') as f:json.dump(r,f,indent=2)
    print(json.dumps(r));sys.exit(0 if all(r['policies'].values()) and not r['contains_destroy_or_replace'] else 1)
