from checkov.terraform.checks.resource.base_resource_check import BaseResourceCheck
from checkov.common.models.enums import CheckResult,CheckCategories
import ipaddress
class SSHSources(BaseResourceCheck):
    def __init__(self):
        super().__init__(name="SSH ingress must use narrow explicit operator CIDRs",id="CKV_VB_1",categories=[CheckCategories.NETWORKING],supported_resources=["cloudstack_security_group_rule"])
    def scan_resource_conf(self,conf):
        for r in conf.get('rule',[]):
            if r.get('traffic_type',['ingress'])[0]!='ingress':continue
            ports=r.get('ports',[])
            if len(ports)==1 and isinstance(ports[0],list):ports=ports[0]
            if r.get('protocol',['tcp'])[0] in {'all','-1'} and not ports:return CheckResult.FAILED
            if any('${' in p or p.startswith('var.') for p in ports):return CheckResult.UNKNOWN
            matches=any(p=='22' or ('-' in p and all(x.isdigit() for x in p.split('-')) and int(p.split('-')[0])<=22<=int(p.split('-')[1])) for p in ports)
            if not matches:continue
            cidrs=r.get('cidr_list',[])
            if len(cidrs)==1 and isinstance(cidrs[0],list):cidrs=cidrs[0]
            if not cidrs:return CheckResult.FAILED
            try:
                if any(ipaddress.ip_network(c).version!=4 or ipaddress.ip_network(c).prefixlen<24 for c in cidrs):return CheckResult.FAILED
            except ValueError:return CheckResult.UNKNOWN
        return CheckResult.PASSED
check=SSHSources()
