from pathlib import Path
import unittest,json,sys
R=Path(__file__).resolve().parents[1];tests=[]
class Result(unittest.TextTestResult):
 def addSuccess(self,test):super().addSuccess(test);tests.append({'test_id':test.id(),'status':'PASS'})
 def addFailure(self,test,err):super().addFailure(test,err);tests.append({'test_id':test.id(),'status':'FAIL','error':self._exc_info_to_string(err,test)})
 def addError(self,test,err):super().addError(test,err);tests.append({'test_id':test.id(),'status':'ERROR','error':self._exc_info_to_string(err,test)})
 def addSkip(self,test,reason):super().addSkip(test,reason);tests.append({'test_id':test.id(),'status':'NOT_RUN','reason':reason})
suite=unittest.TestLoader().discover(str(R/'backend/tests/financial'),pattern='test*.py');result=unittest.TextTestRunner(resultclass=Result,verbosity=2).run(suite);Path(sys.argv[1]).write_text(json.dumps({'implementation':'formal','tests':tests},indent=2));raise SystemExit(0 if result.wasSuccessful() and tests and all(t['status']=='PASS' for t in tests) else 1)
