"""Formal M1.2 per-test evidence with executed assertions and source definition hashes."""
from pathlib import Path
import unittest,json,sys,inspect,ast,hashlib
R=Path(__file__).resolve().parents[1];observed=[]
def definition_hash(node):
 # Python 3.12 added the empty FunctionDef.type_params field to ast.dump().
 # Omitting this default preserves the existing definition hashes across
 # supported Python versions without changing what is being tested.
 return hashlib.sha256(ast.dump(node,include_attributes=False).replace(', type_params=[]','').encode()).hexdigest()
class Result(unittest.TextTestResult):
 def startTest(self,test):
  test._assertions=0;tree=ast.parse(Path(inspect.getfile(test.__class__)).read_text());cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name==test.__class__.__name__);node=next(n for n in cls.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==test._testMethodName);test._definition_sha=definition_hash(node)
  for name in dir(test):
   if name.startswith('assert') and callable(getattr(test,name)):
    original=getattr(test,name)
    def wrapped(*a,_fn=original,**kw):test._assertions+=1;return _fn(*a,**kw)
    setattr(test,name,wrapped)
  super().startTest(test)
 def item(self,test,status,error=None):observed.append(dict(test_id=test.id(),status=status,assertions=test._assertions,definition_sha256=test._definition_sha,error=error))
 def addSuccess(self,test):super().addSuccess(test);self.item(test,'PASS')
 def addFailure(self,test,err):super().addFailure(test,err);self.item(test,'FAIL',self._exc_info_to_string(err,test))
 def addError(self,test,err):super().addError(test,err);self.item(test,'ERROR',self._exc_info_to_string(err,test))
 def addSkip(self,test,reason):super().addSkip(test,reason);self.item(test,'NOT_RUN',reason)
suite=unittest.TestLoader().discover(str(R/'backend/tests/market'));result=unittest.TextTestRunner(verbosity=2,resultclass=Result).run(suite);required=json.loads((R/'M12_REQUIRED_TESTS.json').read_text());actual={x['test_id']:x for x in observed};bindings=all(k in actual and actual[k]['status']=='PASS' and actual[k]['assertions']>=v['min_assertions'] and actual[k]['definition_sha256']==v['definition_sha256'] for k,v in required.items());status='PASS' if result.wasSuccessful() and bindings and len(required)==len(actual) else 'FAIL';Path(sys.argv[1]).write_text(json.dumps(dict(status=status,required_binding=bindings,tests=observed),indent=2));raise SystemExit(0 if status=='PASS' else 1)
