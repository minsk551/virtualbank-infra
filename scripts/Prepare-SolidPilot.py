"""Read-only API fetch and local bootstrap preparation. Never execute original UserData."""
import argparse,base64,copy,datetime,hashlib,hmac,ipaddress,json,os,re,sys,urllib.parse,urllib.request
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
import yaml

TEMPLATE="5e526193-3f7d-4929-bf6b-bc3360f2a3d8"
USERDATA="205c3e98-2007-4bab-9354-ee5e5845bbca"
def sha(data): return hashlib.sha256(data).hexdigest()
def api(command,extra):
    if command not in {"listTemplates","listUserData"}: raise ValueError("Read-only command denied")
    url=os.environ["CLOUDSTACK_API_URL"]; key=os.environ["CLOUDSTACK_API_KEY"]; secret=os.environ["CLOUDSTACK_SECRET_KEY"]
    if not url.startswith("https://") or os.environ.get("TF_LOG") or os.environ.get("TF_LOG_PATH"):
        raise ValueError("HTTPS and no Terraform debug logging required")
    p={"command":command,"apikey":key,"response":"json",**extra}
    encoded="&".join(f"{k}={urllib.parse.quote_plus(str(v))}" for k,v in sorted(p.items(),key=lambda x:x[0].lower()))
    signature=base64.b64encode(hmac.new(secret.encode(),encoded.lower().replace("+","%20").encode(),hashlib.sha1).digest()).decode()
    req=urllib.request.Request(url,data=(encoded+"&signature="+urllib.parse.quote_plus(signature)).encode(),method="POST")
    with urllib.request.urlopen(req,timeout=45) as r: data=json.load(r)
    result=data[command.lower()+"response"]
    if "errorcode" in result: raise ValueError("API rejected read-only request")
    return result

def fetch(out):
    for name in ("CLOUDSTACK_API_URL","CLOUDSTACK_API_KEY","CLOUDSTACK_SECRET_KEY"):
        if not os.environ.get(name): raise ValueError("Missing existing process credentials")
    t=api("listTemplates",{"templatefilter":"executable","id":TEMPLATE})
    rows=t.get("template",[])
    if len(rows)!=1 or rows[0].get("userdataid")!=USERDATA or rows[0].get("userdatapolicy")!="ALLOWOVERRIDE":
        raise ValueError("Template association changed; inspect before overriding")
    r=api("listUserData",{"id":USERDATA,"listall":"true"})
    rows=r.get("userdata",[])
    if len(rows)!=1 or rows[0].get("id")!=USERDATA or rows[0].get("name")!="init-password-with-mirror":
        raise ValueError("Expected linked original UserData was not returned")
    raw=base64.b64decode(rows[0]["userdata"],validate=True)
    raw.decode("utf-8")
    if not raw or len(raw)>900000: raise ValueError("Unexpected original size")
    out.mkdir(parents=True,exist_ok=True)
    (out/"original-userdata.txt").write_bytes(raw)
    report={"template_id":TEMPLATE,"userdata_id":USERDATA,"userdata_name":rows[0]["name"],
        "policy":"ALLOWOVERRIDE","original_sha256":sha(raw),"fetched_at":datetime.datetime.now(datetime.timezone.utc).isoformat()}
    (out/"original-receipt.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    return report

def prepare(root,out,pubkey,cidrs,scope="ACTUAL_SOLID_INPUTS",standalone=False):
    if standalone:
        # This is a new configuration, never a substitute labelled as a fetched original.
        original=b""
        source={"template_id":TEMPLATE}
        text="#cloud-config\n{}\n"
    else:
        original=(out/"original-userdata.txt").read_bytes()
        source=json.loads((out/"original-receipt.json").read_text(encoding="utf-8"))
        if sha(original)!=source["original_sha256"]: raise ValueError("Original content changed since fetch")
        text=original.decode("utf-8")
    if "__VB_NODE__" in text or "__VB_ROLE__" in text: raise ValueError("Reserved substitution marker in original")
    key=Path(pubkey).read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp256) [A-Za-z0-9+/=]+(?: [^\r\n]*)?",key):
        raise ValueError("Require one SSH PUBLIC key line")
    cidrs=sorted(set(cidrs))
    for c in cidrs:
        n=ipaddress.ip_network(c)
        if n.version!=4 or n.prefixlen<24: raise ValueError("Only narrow explicit IPv4 admin sources")
    fw='table inet virtualbank {\n chain input {\n  type filter hook input priority -10; policy drop;\n  iifname "lo" accept\n  ct state invalid drop\n  ct state established,related accept\n  ip protocol icmp accept\n  meta l4proto ipv6-icmp accept\n  udp sport 67 udp dport 68 accept\n'
    for c in cidrs: fw+=f"  ip saddr {c} tcp dport 22 accept\n"
    fw+=" }\n}\n"
    apply=(root/"scripts/solid/apply-firewall.sh").read_text(encoding="utf-8")
    service="[Unit]\nDescription=VirtualBank host input firewall\nAfter=local-fs.target\nBefore=ssh.service docker.service\n[Service]\nType=oneshot\nRemainAfterExit=yes\nExecStart=/usr/local/sbin/vb-apply-firewall /etc/virtualbank/firewall.nft\nExecReload=/usr/local/sbin/vb-apply-firewall /etc/virtualbank/firewall.nft\n[Install]\nWantedBy=multi-user.target\n"
    harden=(root/"scripts/solid/bootstrap-finalize.py").read_text(encoding="utf-8")
    def wf(path,content,mode="0600"): return {"path":path,"owner":"root:root","permissions":mode,"content":content}
    overlay={
        "hostname":"vb-__VB_NODE__","manage_etc_hosts":True,"ssh_pwauth":False,"disable_root":True,
        "users":["default",{"name":"vbadmin","shell":"/bin/bash","groups":["sudo"],"sudo":["ALL=(ALL) NOPASSWD:ALL"],"lock_passwd":True,"ssh_authorized_keys":[key]}],
        "package_update":True,"packages":["nftables"],
        "write_files":[
            wf("/etc/virtualbank-role","__VB_ROLE__\n","0644"),wf("/etc/virtualbank-node","__VB_NODE__\n","0644"),
            wf("/etc/virtualbank/firewall.nft",fw),
            wf("/usr/local/sbin/vb-apply-firewall",apply,"0700"),
            wf("/usr/local/sbin/vb-bootstrap-finalize",harden,"0700"),
            wf("/etc/systemd/system/virtualbank-firewall.service",service,"0644"),
            wf("/etc/ssh/sshd_config.d/00-virtualbank.conf","PermitRootLogin no\nPasswordAuthentication no\nKbdInteractiveAuthentication no\nX11Forwarding no\nAllowTcpForwarding local\n","0644")],
        "runcmd":[["/usr/local/sbin/vb-bootstrap-finalize"]]
    }
    if text.lstrip().startswith("#cloud-config"):
        base=yaml.safe_load(text) or {}
        if not isinstance(base,dict): raise ValueError("Original cloud-config is not a mapping")
        merged=copy.deepcopy(base)
        for name,value in overlay.items():
            if name in {"users","packages","write_files","runcmd"}:
                prior=merged.get(name,[])
                if not isinstance(prior,list): raise ValueError("Unsupported original list shape: "+name)
                if name=="users" and any(isinstance(u,dict) and u.get("name")=="vbadmin" for u in prior):
                    raise ValueError("Original already defines vbadmin; review conflict")
                if name=="write_files":
                    collisions={i.get("path") for i in prior if isinstance(i,dict)} & {i["path"] for i in value}
                    if collisions: raise ValueError("Original write_files path conflicts; review locally")
                merged[name]=prior+[v for v in value if v not in prior]
            else: merged[name]=value
        result="#cloud-config\n"+yaml.safe_dump(merged,sort_keys=False)
        kind="standalone-cloud-config" if standalone else "cloud-config"
        preserved_keys=sorted(set(base)-set(overlay))
        preserved=not standalone
        for k in preserved_keys:
            if merged[k]!=base[k]: raise AssertionError("Untouched original key changed")
        for k in ("users","packages","write_files","runcmd"):
            if k in base and merged[k][:len(base[k])]!=base[k]: raise AssertionError("Original list prefix changed")
    elif text.startswith("#!"):
        # The original shell script may configure the required apt mirror.
        # Install nftables in the finalizer AFTER that script, not in an earlier cloud-init module.
        overlay.pop("packages",None);overlay.pop("package_update",None)
        mime=MIMEMultipart("mixed",boundary="===============VIRTUALBANK_PRESERVED_USERDATA==")
        part=MIMEText(text,"x-shellscript","utf-8"); part.add_header("Content-Disposition","attachment",filename="00-original.sh");mime.attach(part)
        part=MIMEText("#cloud-config\n"+yaml.safe_dump(overlay,sort_keys=False),"cloud-config","utf-8")
        part.add_header("Content-Disposition","attachment",filename="99-virtualbank.yaml");mime.attach(part)
        result=mime.as_string(); kind="shellscript-preserved-in-MIME"; preserved_keys=[]; preserved=True
    else: raise ValueError("Original format requires review: only cloud-config and shellscript supported")
    data=result.encode("utf-8")
    (out/"merged-userdata.txt").write_bytes(data)
    report={"status":"PREPARED_NOT_EXECUTED","scope":scope,"original_preserved":preserved,
        "original_sha256":None if standalone else sha(original),"userdata_sha256":sha(data),"original_format":kind,
        "original_keys_retained":preserved_keys,"security_overrides":["ssh_pwauth=false","disable_root=true","known public-key-only vbadmin","default-drop host firewall"],
        "admin_cidrs":cidrs,"login_user":"vbadmin","services_started":False,"template_id":TEMPLATE,"userdata_id":USERDATA,
        "runtime_verified":False,"cloud_init_verified":False}
    report["template_id"]=source.get("template_id",TEMPLATE)
    report.update({"bootstrap_strategy":"standalone" if standalone else "preserve",
        "linked_userdata_overridden":standalone,"template_policy":"ALLOWOVERRIDE",
        "limitations":["Original UserData not retrieved or preserved; template mirror/password setup is replaced. Package access and cloud-init require pilot runtime validation."] if standalone else []})
    (out/"bootstrap-receipt.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    return report

def main():
    p=argparse.ArgumentParser();p.add_argument("--project-root",type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument("--var-file",type=Path,required=True);p.add_argument("--public-key-file",type=Path,default=Path.home()/".ssh/finsh_bastion.pub")
    p.add_argument("--pilot-runtime-evidence",type=Path)
    p.add_argument("--mode",choices=["pilot","full"],default="pilot");p.add_argument("--bootstrap-strategy",choices=["preserve","standalone"],default="preserve");a=p.parse_args()
    root=a.project_root.resolve();out=root/"local-private/T04/bootstrap"/(a.mode+"-standalone" if a.bootstrap_strategy=="standalone" else a.mode)
    try:
        import hcl2
        with a.var_file.open(encoding="utf-8-sig") as handle:
            v=json.load(handle) if a.var_file.name.endswith('.json') else hcl2.load(handle)
        if v.get("bootstrap_scope","ACTUAL_SOLID_INPUTS")!="ACTUAL_SOLID_INPUTS": raise ValueError("Synthetic input not allowed for actual preparation")
        cidrs=v.get("pilot_admin_cidrs",[]) if a.mode=="pilot" else v.get("admin_cidrs",[])
        if a.bootstrap_strategy=="standalone":
            evidence=None
            if a.mode=="full":
                if not a.pilot_runtime_evidence: raise ValueError("Full standalone requires actual pilot runtime evidence")
                from solid.pilot_evidence import validate
                evidence=validate(a.pilot_runtime_evidence,cidrs)
            if v.get("template_id")!=TEMPLATE: raise ValueError("Standalone template does not match the selected input")
            rows=api("listTemplates",{"templatefilter":"executable","id":TEMPLATE}).get("template",[])
            if len(rows)!=1 or rows[0].get("id")!=TEMPLATE or rows[0].get("userdatapolicy")!="ALLOWOVERRIDE":
                raise ValueError("Selected template does not explicitly allow a UserData override")
            out.mkdir(parents=True,exist_ok=True)
            r=prepare(root,out,a.public_key_file,cidrs,standalone=True)
            if evidence:
                r['pilot_runtime_evidence']=evidence
                r['limitations']=['Original template UserData replaced. Earlier pilot runtime passed; these new VMs remain unverified until deployed.']
                (out/'bootstrap-receipt.json').write_text(json.dumps(r,indent=2),encoding='utf-8')
        else:
            fetch(out);r=prepare(root,out,a.public_key_file,cidrs)
        overrides={"deployment_mode":a.mode,"bootstrap_scope":"ACTUAL_SOLID_INPUTS","bootstrap_strategy":a.bootstrap_strategy,
            "bootstrap_user_data_file":str(out/"merged-userdata.txt"),"bootstrap_receipt_file":str(out/"bootstrap-receipt.json")}
        (out/"bootstrap.auto.tfvars.json").write_text(json.dumps(overrides,indent=2),encoding="utf-8")
        print(json.dumps({"status":r["status"],"original_format":r["original_format"],"original_preserved":r["original_preserved"],"bootstrap_strategy":a.bootstrap_strategy,"runtime_verified":False,
            "original_keys_retained":r["original_keys_retained"],"raw_content_printed":False,"cloud_changes":False}))
    except Exception as e:
        tb=e.__traceback__
        while tb:
            if tb.tb_frame.f_code.co_filename==__file__:
                print("FAILED_AT: "+tb.tb_frame.f_code.co_name+" line "+str(tb.tb_lineno),file=sys.stderr)
            tb=tb.tb_next
        print("Bootstrap preparation blocked ("+type(e).__name__+"). Check process credentials, API access, public-key path and private local inputs; no raw response printed.",file=sys.stderr)
        return 1
    return 0
if __name__=="__main__":sys.exit(main())
