import unittest
from acceptance import soak_accepted,backend_soak_accepted,gate
class AcceptanceTests(unittest.TestCase):
 def valid(self):return {'status':'PASS','actual_monotonic_seconds':1800,'session_rotations':3,'normal_window_close_backend_alive':True,'backups':[{}, {}, {}],'events':[{'id':x,'status':'PASS'} for x in ['process_pause_resume','backend_restart_during_soak','bounded_memory_guard_and_cancel']]}
 def test_real_30min(self):self.assertTrue(soak_accepted(self.valid()))
 def test_short_pass_rejected(self):
  data=self.valid();data['actual_monotonic_seconds']=128;self.assertFalse(soak_accepted(data))
 def test_wall_clock_cannot_replace_active_time(self):
  data=self.valid();data.update(actual_wall_seconds=1800,actual_monotonic_seconds=900);self.assertFalse(soak_accepted(data))
 def test_manual_interruption_not_pass(self):
  data=self.valid();data['status']='INTERRUPTED_BY_USER';self.assertFalse(soak_accepted(data))
 def test_missing_recovery_not_pass(self):
  data=self.valid();data['events']=[];self.assertFalse(soak_accepted(data))
 def test_incomplete_local_gate(self):self.assertEqual(gate([{'id':'install_signature','status':'PASS'}]),2)
 def test_failed_gate(self):self.assertEqual(gate([{'id':'install_signature','status':'FAIL'}]),1)
 def test_duplicate_gate(self):self.assertEqual(gate([{'id':'install_signature','status':'PASS'}]*2),3)
 def test_ui_block_does_not_erase_backend_completion(self):
  data=self.valid();data.update(status='BLOCKED',backend_continuity_status='PASS',normal_window_close_backend_alive=False,heartbeats=[{}]*100)
  self.assertTrue(backend_soak_accepted(data));self.assertFalse(soak_accepted(data))
 def test_short_backend_cannot_pass(self):
  data=self.valid();data.update(backend_continuity_status='PASS',actual_monotonic_seconds=1450,heartbeats=[{}]*100)
  self.assertFalse(backend_soak_accepted(data))
if __name__=='__main__':unittest.main()
