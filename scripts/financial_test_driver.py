from pathlib import Path
import unittest,json,sys,functools,inspect,ast,hashlib
R=Path(__file__).resolve().parents[1];tests=[]
def definition_hash(node):
 # Python 3.12 added the empty FunctionDef.type_params field to ast.dump().
 # Omitting this default keeps the locked test bindings stable across the
 # project's supported Python versions without changing the test definition.
 return hashlib.sha256(ast.dump(node,include_attributes=False).replace(', type_params=[]','').encode()).hexdigest()
class Result(unittest.TextTestResult):
 def startTest(self,test):
  test._assertion_count=0
  try:
   tree=ast.parse(Path(inspect.getfile(test.__class__)).read_text());cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name==test.__class__.__name__);method=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name==test._testMethodName);test._definition_sha=definition_hash(method)
  except Exception:test._definition_sha=None
  for name in dir(test):
   if name.startswith('assert') and callable(getattr(test,name)):
    original=getattr(test,name)
    def wrapped(*args,_original=original,**kwargs):
     test._assertion_count+=1;return _original(*args,**kwargs)
    setattr(test,name,wrapped)
  super().startTest(test)

 def addSuccess(self,test):super().addSuccess(test);tests.append({'test_id':test.id(),'status':'PASS','assertions':test._assertion_count,'definition_sha256':test._definition_sha})
 def addFailure(self,test,err):super().addFailure(test,err);tests.append({'test_id':test.id(),'status':'FAIL','error':self._exc_info_to_string(err,test)})
 def addError(self,test,err):super().addError(test,err);tests.append({'test_id':test.id(),'status':'ERROR','error':self._exc_info_to_string(err,test)})
 def addSkip(self,test,reason):super().addSkip(test,reason);tests.append({'test_id':test.id(),'status':'NOT_RUN','reason':reason})
loader=unittest.TestLoader();suite=unittest.TestSuite([loader.discover(str(R/'backend/tests/financial'),pattern='test*.py'),unittest.TestLoader().discover(str(R/'backend/tests/center'),pattern='test*.py'),unittest.TestLoader().discover(str(R/'backend/tests/market'),pattern='test_data_completion.py')]);result=unittest.TextTestRunner(resultclass=Result,verbosity=2).run(suite);Path(sys.argv[1]).write_text(json.dumps({'implementation':'formal','tests':tests},indent=2));raise SystemExit(0 if result.wasSuccessful() and tests and all(t['status']=='PASS' for t in tests) else 1)
