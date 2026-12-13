import json
import os
import subprocess
import sys
from pathlib import Path


os.chdir(Path(__file__).resolve().parents[1])

config = json.loads(subprocess.check_output([
    "docker", "compose",
    "--env-file", "images.env",
    "--env-file", ".env",
    "config", "--format", "json"
]))

credentials = config["services"]["minio"]["environment"]

user = credentials["MINIO_ROOT_USER"]
password = credentials["MINIO_ROOT_PASSWORD"]

env = os.environ.copy()
env["MC_HOST_cloudguard"] = (
    f"http://{user}:{password}@minio:9000"
)

images = dict(
    line.strip().split("=", 1)
    for line in Path("images.env").read_text().splitlines()
    if line.strip() and not line.startswith("#")
)

subprocess.run([
    "docker", "run", "--rm", "-i",
    "--network", "cloudguard-storage_cloud_network",
    "-e", "MC_HOST_cloudguard",
    "-v", f"{Path('policies').resolve()}:/policies:ro",
    images["MINIO_CLIENT_IMAGE"],
    *sys.argv[1:]
], env=env, check=True)
