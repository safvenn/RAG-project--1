"""Deployment helper. Never prints secret material. Run only with deployment approval."""
import sys, os, json, subprocess, secrets, pathlib, base64
sys.path.insert(0, str(pathlib.Path('.deployment-tools').resolve()))
import boto3
ROOT=pathlib.Path('.deployment'); ROOT.mkdir(exist_ok=True)
REGION='ap-south-1'; NAME='rag-live-20261125'
DOCKER=r'C:\Users\rehan\AppData\Local\Programs\DockerDesktop\resources\bin\docker.exe'
SESSION=None
def client(s):
    global SESSION
    if SESSION is None:
        c=boto3.Session(profile_name='default').client('sts',region_name=REGION).assume_role(RoleArn='arn:aws:iam::651770526808:role/rag-live-20261125-publisher',RoleSessionName='rag-publish')['Credentials']
        SESSION=boto3.Session(aws_access_key_id=c['AccessKeyId'],aws_secret_access_key=c['SecretAccessKey'],aws_session_token=c['SessionToken'],region_name=REGION)
    return SESSION.client(s)
def prepare():
    identity=client('sts').get_caller_identity()
    assert identity['Account']=='651770526808', 'Account mismatch'
    values={}
    for line in pathlib.Path('.env').read_text().splitlines():
        if '=' in line and not line.lstrip().startswith('#'):
            k,v=line.split('=',1); values[k.strip()]=v.strip().strip('\"').strip("'")
    key=values.get('GROQ_API_KEY') or values.get('GROK_API_KEY')
    assert key, 'Missing Groq API key'
    password=secrets.token_urlsafe(24); origin=secrets.token_urlsafe(32)
    path=ROOT/'access.json'
    if path.exists():
        a=json.loads(path.read_text()); password=a['password']; origin=a['origin']
    else: path.write_text(json.dumps({'username':'admin','password':password,'origin':origin}))
    sm=client('secretsmanager')
    try:
        arn=sm.create_secret(Name=NAME,SecretString=json.dumps({'GROQ_API_KEY':key,'APP_PASSWORD':password,'ORIGIN_TOKEN':origin}),Tags=[{'Key':'Project','Value':NAME}])['ARN']
    except sm.exceptions.ResourceExistsException:
        arn=sm.describe_secret(SecretId=NAME)['ARN']
    (ROOT/'secret-arn.txt').write_text(arn)
    auth=client('ecr').get_authorization_token()['authorizationData'][0]
    pw=base64.b64decode(auth['authorizationToken']).decode().split(':',1)[1]
    subprocess.run([DOCKER,'login','--username','AWS','--password-stdin',auth['proxyEndpoint']],input=pw,text=True,check=True,capture_output=True)
    print('AWS identity verified; Secrets Manager configured; Docker authenticated.')
def image():
    uri='651770526808.dkr.ecr.ap-south-1.amazonaws.com/'+NAME+':release-1'
    subprocess.run([DOCKER,'build','-f','Dockerfile.cloud','-t',uri,'.'],check=True)
    subprocess.run([DOCKER,'push',uri],check=True)
    (ROOT/'image.txt').write_text(uri)
def smoke():
    values={}
    for line in pathlib.Path('.env').read_text().splitlines():
        if '=' in line and not line.lstrip().startswith('#'):
            k,v=line.split('=',1); values[k.strip()]=v.strip().strip('\"').strip("'")
    path=ROOT/'smoke.env'
    path.write_text('GROQ_API_KEY='+str(values.get('GROQ_API_KEY') or values.get('GROK_API_KEY'))+'\nAPP_PASSWORD=preflight\nORIGIN_TOKEN=preflight\n')
    try:
        subprocess.run([DOCKER,'run','-d','--name','rag-live-preflight-20261125','--env-file',str(path),'-p','127.0.0.1:18000:8000','651770526808.dkr.ecr.ap-south-1.amazonaws.com/'+NAME+':release-1'],check=True)
    finally:
        path.unlink()
if __name__=='__main__':
    {'prepare':prepare,'image':image,'smoke':smoke}[sys.argv[1]]()
