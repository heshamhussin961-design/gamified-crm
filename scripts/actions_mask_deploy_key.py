"""Register decoded deployment material with the runner before exporting it."""
import base64
import os
import secrets
import sys


def export(encoded,environment_file,emit=print):
    value=base64.b64decode(''.join(encoded.split()),validate=True).decode('utf-8')
    if not value.strip() or '\x00' in value:raise ValueError('Invalid deployment material')
    # GitHub's workflow command protocol requires escaping multiline values.
    escaped=value.replace('%','%25').replace('\r','%0D').replace('\n','%0A')
    emit('::add-mask::'+escaped,flush=True)
    delimiter='DEPLOY_'+secrets.token_hex(16)
    with open(environment_file,'a',encoding='utf-8',newline='\n') as stream:
        stream.write('SSH_KEY<<'+delimiter+'\n'+value.rstrip('\r\n')+'\n'+delimiter+'\n')


if __name__=='__main__':
    try:export(os.environ['DEPLOY_KEY_B64'],os.environ['GITHUB_ENV'])
    except Exception:
        # Never include decoded material or a decoder's input in an error message.
        print('Deployment material could not be prepared safely',file=sys.stderr)
        raise SystemExit(1) from None
