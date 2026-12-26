from pathlib import Path
from zipfile import ZipFile, ZipInfo

here = Path(__file__).resolve().parent
out = here.parents[1]/"infrastructure/terraform/modules/cloudguard_audit/v2/code"
out.mkdir(parents=True, exist_ok=True)
for stem in ("activity","process"):
    with ZipFile(out/(stem+".zip"), "w") as z:
        z.writestr(ZipInfo(stem+".py"), (here/(stem+".py")).read_bytes())
    print(out/(stem+".zip"))
