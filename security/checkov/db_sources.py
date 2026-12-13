from checkov.terraform.checks.resource.base_resource_check import BaseResourceCheck
from checkov.common.models.enums import CheckResult,CheckCategories
class DBSources(BaseResourceCheck):
    def __init__(self):
        super().__init__(name="PostgreSQL ingress must use role security-group references",id="CKV_VB_2",categories=[CheckCategories.NETWORKING],supported_resources=["cloudstack_security_group_rule"])
    def scan_resource_conf(self,conf):
        for r in conf.get('rule',[]):
            if r.get('traffic_type',['ingress'])[0]!='ingress':continue
            ports=r.get('ports',[])
            if len(ports)==1 and isinstance(ports[0],list):ports=ports[0]
            if r.get('protocol',['tcp'])[0] in {'all','-1'} and not ports:return CheckResult.FAILED
            if any('${' in p or p.startswith('var.') for p in ports):return CheckResult.UNKNOWN
            matches=any(p=='5432' or ('-' in p and all(x.isdigit() for x in p.split('-')) and int(p.split('-')[0])<=5432<=int(p.split('-')[1])) for p in ports)
            if not matches:continue
            cidrs=r.get('cidr_list',[]);sgs=r.get('user_security_group_list',[])
            if len(cidrs)==1 and isinstance(cidrs[0],list):cidrs=cidrs[0]
            if len(sgs)==1 and isinstance(sgs[0],list):sgs=sgs[0]
            if cidrs or not sgs:return CheckResult.FAILED
        return CheckResult.PASSED
check=DBSources()
