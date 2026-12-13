"""Generate deterministic public fixtures. No API and no real keys."""
import importlib.util,json,base64,struct
from pathlib import Path
R=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("pilotprep",R/"scripts/Prepare-SolidPilot.py")
prep=importlib.util.module_from_spec(spec);spec.loader.exec_module(prep)
def main():
    original=b"#cloud-config\napt:\n  preserve_sources_list: true\npackages: [ca-certificates]\nruncmd:\n  - [touch, /run/original-preserved]\n"
    blob=struct.pack(">I",11)+b"ssh-ed25519"+struct.pack(">I",32)+bytes(range(32))
    for mode in ("pilot","full"):
        out=R/"terraform/tests/fixtures"/mode;out.mkdir(parents=True,exist_ok=True)
        (out/"original-userdata.txt").write_bytes(original)
        (out/"original-receipt.json").write_text(json.dumps({"original_sha256":prep.sha(original),"template_id":"fixture-ubuntu"}))
        pub=out/"synthetic.pub";pub.write_text("ssh-ed25519 "+base64.b64encode(blob).decode()+" SYNTHETIC_OFFLINE_ONLY\n")
        prep.prepare(R,out,pub,["198.51.100.10/32"],scope="SYNTHETIC_OFFLINE_ONLY")
    print("SYNTHETIC_OFFLINE_ONLY fixtures prepared; no CloudStack connection.")
if __name__=="__main__":main()
