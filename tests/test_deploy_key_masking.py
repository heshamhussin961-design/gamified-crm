import base64
from scripts.actions_mask_deploy_key import export


def test_registers_multiline_mask_before_export(tmp_path):
    path=tmp_path/'runner-env';events=[]
    value='fixture%first\r\nfixture-second\n'
    def emit(message,**kwargs):
        assert not path.exists()
        events.append(message)
        assert kwargs['flush']
    encoded=base64.b64encode(value.encode()).decode()
    export(encoded[:8]+'\n'+encoded[8:]+'\n',path,emit)
    assert events==['::add-mask::fixture%25first%0D%0Afixture-second%0A']
    written=path.read_text()
    assert written.startswith('SSH_KEY<<DEPLOY_')
    assert 'fixture%first\nfixture-second\n' in written
    assert written.splitlines()[0].split('<<')[1]==written.splitlines()[-1]
