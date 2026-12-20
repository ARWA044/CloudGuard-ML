"""Stage fictional, variably sized S3 objects in the local CloudGuard laboratory.

This produces REAL MinIO PutObject operations, not synthesized audit events.
Only creates keys with the fixed cg-lab- prefix; never deletes existing data.
"""
import argparse
import hashlib
from pathlib import Path
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parents[2]
BUCKETS = ('public', 'finance', 'confidentiel')
SIZES = (65536, 131072, 262144, 524288, 1048576, 2097152, 3145728, 4194304)


def read_env(path):
    result = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            k, v = line.split('=', 1)
            result[k.strip()] = v.strip().strip('"')
    return result


def payload(bucket, index, length):
    seed = hashlib.sha256(f'cloudguard-fake:{bucket}:{index}'.encode()).digest()
    return (seed * ((length + len(seed) - 1) // len(seed)))[:length]


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--endpoint', default='http://127.0.0.1:9000')
    p.add_argument('--overwrite', action='store_true', help='Explicitly replace cg-lab-* test objects')
    a = p.parse_args()
    if a.endpoint != 'http://127.0.0.1:9000':
        p.error('This lab script is restricted to the local MinIO endpoint')
    env_path = ROOT / 'infrastructure/minio/.env'
    if not env_path.is_file():
        p.error('Missing local MinIO .env')
    env = read_env(env_path)
    s3 = boto3.client('s3', endpoint_url=a.endpoint, region_name='us-east-1',
        aws_access_key_id=env['MINIO_ROOT_USER'], aws_secret_access_key=env['MINIO_ROOT_PASSWORD'],
        config=Config(signature_version='s3v4'))
    count = 0
    for bucket in BUCKETS:
        for i, length in enumerate(SIZES, 1):
            key = f'cg-lab-{i:02d}.bin'
            try:
                s3.head_object(Bucket=bucket, Key=key)
                exists = True
            except ClientError as exc:
                status = exc.response['ResponseMetadata']['HTTPStatusCode']
                if status != 404:
                    raise
                exists = False
            if exists and not a.overwrite:
                print(f'SKIP {bucket}/{key} already exists')
                continue
            s3.put_object(Bucket=bucket, Key=key,
                Body=payload(bucket, i, length), ContentType='application/octet-stream',
                Metadata={'cloudguard-fixture': 'fictional'})
            count += 1
            print(f'CREATED {bucket}/{key} ({length} bytes)')
    print(f'New test objects: {count}; existing objects preserved.')


if __name__ == '__main__':
    main()
