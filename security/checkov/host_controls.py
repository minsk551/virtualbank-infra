from checkov.terraform.checks.resource.base_resource_check import BaseResourceCheck
from checkov.common.models.enums import CheckResult,CheckCategories
class NoSG(BaseResourceCheck):
    def __init__(self):
        super().__init__(name="DKU instances use preserved host-firewall bootstrap, not unsupported SG/keypair",id="CKV_VB_3",categories=[CheckCategories.NETWORKING],supported_resources=["cloudstack_instance"])
    def scan_resource_conf(self,conf):
        if any(conf.get(x) for x in ("security_group_ids","security_group_names","keypair")):return CheckResult.FAILED
        return CheckResult.PASSED if conf.get("user_data") else CheckResult.FAILED
class HostContract(BaseResourceCheck):
    def __init__(self):
        super().__init__(name="Host firewall contract defaults to deny and never opens database at bootstrap",id="CKV_VB_4",categories=[CheckCategories.NETWORKING],supported_resources=["terraform_data"])
    def scan_resource_conf(self,conf):
        data=conf.get("input",[{}])
        if isinstance(data,list):data=data[0] if data else {}
        if not isinstance(data,dict) or "enforcement" not in data:return CheckResult.PASSED
        def get(name):
            v=data.get(name)
            return v[0] if isinstance(v,list) and len(v)==1 else v
        return CheckResult.PASSED if get("enforcement")=="host_nftables" and get("default_input_policy")=="drop" and get("service_ingress_during_boot") is False else CheckResult.FAILED
check_no_sg=NoSG()
check_host_contract=HostContract()
