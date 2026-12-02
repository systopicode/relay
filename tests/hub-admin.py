import importlib.util, unittest, tempfile, pathlib, json, os
from unittest.mock import patch
import sys
sys.dont_write_bytecode = True
spec=importlib.util.spec_from_file_location('hub', str(pathlib.Path(__file__).resolve().parents[1] / 'bin/ubuntu/hub-admin.py'))
hub=importlib.util.module_from_spec(spec); spec.loader.exec_module(hub)
class HubTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
  self.path=pathlib.Path(self.tmp.name)/'config.json'; hub.CONFIG=str(self.path)
  self.config={'client':{'token':{'hmac_secret_key':'preserve-secret'},'allowed_origins':['https://shared.test']},'channel':{'namespaces':[{'name':name,**flags} for name,flags in hub.REQUIRED.items() if name!='device']},'untouched':42}
  self.path.write_text(json.dumps(self.config)); self.path.chmod(0o640)
 def command(self,args):
  return type('Result',(),{'returncode':0})()
 def test_repair_preserves_config_and_permissions(self):
  with patch.object(hub,'run',side_effect=self.command): result=hub.repair(self.config)
  actual=json.loads(self.path.read_text())
  self.assertTrue(result['changed']); self.assertEqual(result['missing'],[])
  self.assertEqual(actual['client']['token']['hmac_secret_key'],'preserve-secret')
  self.assertEqual(actual['client']['allowed_origins'],['https://shared.test'])
  self.assertEqual(actual['untouched'],42); self.assertEqual(self.path.stat().st_mode & 0o777,0o640)
  backups=list(self.path.parent.glob('*.bak-*')); self.assertEqual(len(backups),1); self.assertEqual(backups[0].stat().st_mode & 0o777,0o600)
 def test_noop_does_not_restart(self):
  self.config['channel']['namespaces'].append({'name':'device','allow_subscribe_for_client':True})
  with patch.object(hub,'run',side_effect=self.command) as run: result=hub.repair(self.config)
  self.assertFalse(result['changed']); self.assertFalse(any('restart' in c.args[0] for c in run.call_args_list))
 def test_restrictive_existing_namespace_not_relaxed(self):
  self.config['channel']['namespaces'].append({'name':'device','allow_subscribe_for_client':False})
  original=self.path.read_bytes()
  with self.assertRaises(ValueError): hub.repair(self.config)
  self.assertEqual(self.path.read_bytes(),original)
 def test_invalid_configuration_never_replaces_original(self):
  original=self.path.read_bytes()
  with patch.object(hub,'run',return_value=type('Result',(),{'returncode':1})()):
   with self.assertRaises(ValueError): hub.repair(self.config)
  self.assertEqual(self.path.read_bytes(),original)
 def test_failed_restart_rolls_back(self):
  def run(args): return type('Result',(),{'returncode':1 if 'restart' in args else 0})()
  with patch.object(hub,'run',side_effect=run):
   with self.assertRaises(ValueError): hub.repair(self.config)
  self.assertNotIn('device',[n['name'] for n in json.loads(self.path.read_text())['channel']['namespaces']])
 def test_unknown_action_rejected(self):
  with patch.object(hub.sys,'argv',['helper','shell']):
   with self.assertRaises(ValueError): hub.main()
unittest.main()
