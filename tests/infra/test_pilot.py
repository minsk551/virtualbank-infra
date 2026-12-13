import copy,importlib.util,json,pathlib,tempfile,unittest
from email import policy
from email.parser import Parser
import yaml
R=pathlib.Path(__file__).resolve().parents[2]
def load(name,path):
    s=importlib.util.spec_from_file_location(name,R/path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
prep=load("pilot_prep","scripts/Prepare-SolidPilot.py")
pol=load("host_policy","security/check_plan.py")
class BootstrapTests(unittest.TestCase):
    def build(self,original,mutate=None):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);p=pathlib.Path(t.name)
        (p/"original-userdata.txt").write_bytes(original)
        (p/"original-receipt.json").write_text(json.dumps({"original_sha256":prep.sha(original)}))
        pub=R/"terraform/tests/fixtures/pilot/synthetic.pub"
        if mutate:mutate(p)
        r=prep.prepare(R,p,pub,["198.51.100.10/32"],"SYNTHETIC_OFFLINE_ONLY")
        return p,r
    def test_original_apt_packages_and_commands_preserved(self):
        p,r=self.build(b"#cloud-config\napt:\n  preserve_sources_list: true\npackages: [ca-certificates]\nruncmd: [[touch, /run/original]]\n")
        c=yaml.safe_load((p/"merged-userdata.txt").read_text())
        self.assertEqual(c["apt"],{"preserve_sources_list":True})
        self.assertEqual(c["packages"],["ca-certificates","nftables"])
        self.assertEqual(c["runcmd"][0],["touch","/run/original"])
        self.assertTrue(r["original_preserved"]);self.assertFalse(r["runtime_verified"])
    def test_shell_script_bytes_preserved_as_mime_part(self):
        original=b"#!/bin/sh\nprintf 'original mirror setup\\n'\n"
        p,r=self.build(original);msg=Parser(policy=policy.default).parsestr((p/"merged-userdata.txt").read_text())
        first=[x for x in msg.walk() if x.get_content_type()=="text/x-shellscript"][0]
        self.assertEqual(first.get_payload(decode=True),original)
    def test_original_tampering_rejected(self):
        with self.assertRaises(ValueError):self.build(b"#cloud-config\n",lambda p:(p/"original-userdata.txt").write_text("#cloud-config\nfoo: changed\n"))
    def test_conflicting_security_path_rejected(self):
        with self.assertRaises(ValueError):self.build(b"#cloud-config\nwrite_files:\n- path: /etc/virtualbank/firewall.nft\n  content: unsafe\n")
    def test_known_user_conflict_rejected(self):
        with self.assertRaises(ValueError):self.build(b"#cloud-config\nusers:\n- name: vbadmin\n")
class HostPlanTests(unittest.TestCase):
    def plan(self):
        text=(R/"terraform/tests/fixtures/pilot/merged-userdata.txt").read_text()
        return {"resource_changes":[
            {"type":"terraform_data","name":"security_contract","change":{"actions":["create"],"after":{"input":{
                "deployment_mode":"pilot","bootstrap_admin_cidrs":["198.51.100.10/32"],
                "role_service_sources":{"app":["edge","ops"],"db":["app","db","ops"],"ops":["app"],"edge":["client"]},
                "default_input_policy":"drop","enforcement":"host_nftables","service_ingress_during_boot":False,"ipv6_service_ingress":False}}}},
            {"type":"cloudstack_instance","name":"node","change":{"actions":["create"],"after":{"user_data":text,"keypair":None,"security_group_ids":None}}}]}
    def test_normal_host_plan(self):self.assertTrue(all(pol.check(self.plan()).values()))
    def test_wide_ssh_rejected(self):
        p=self.plan();p["resource_changes"][0]["change"]["after"]["input"]["bootstrap_admin_cidrs"]=["0.0.0.0/0"]
        self.assertFalse(pol.check(p)["P1_ssh_narrow_sources"])
    def test_db_client_source_rejected(self):
        p=self.plan();p["resource_changes"][0]["change"]["after"]["input"]["role_service_sources"]["db"].append("client")
        self.assertFalse(pol.check(p)["P2_db_role_sources"])
    def test_missing_firewall_rejected(self):
        p=self.plan();p["resource_changes"][1]["change"]["after"]["user_data"]="#cloud-config\nssh_pwauth: false\n"
        self.assertFalse(pol.check(p)["P3_bootstrap_default_deny"])
    def test_SG_or_destruction_rejected(self):
        p=self.plan();p["resource_changes"].append({"type":"cloudstack_security_group","change":{"actions":["delete"]}})
        self.assertFalse(pol.check(p)["P4_no_SG_or_destruction"])
    def test_unknown_bootstrap_rejected(self):
        p=self.plan();p["resource_changes"][1]["change"]["after"]["user_data"]=None
        self.assertFalse(pol.check(p)["P3_bootstrap_default_deny"])
