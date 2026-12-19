import{compareDecimal,decimalKey}from'../apps/web/src/decimal-sort.ts';import assert from'node:assert/strict';
assert.equal(compareDecimal('10000000000000001','10000000000000000'),1);
assert.equal(compareDecimal('1.00000001','1.00000000'),1);
assert.equal(compareDecimal('1e2','100.00000000'),0);
assert.equal(compareDecimal(null,'0'),-1);assert.equal(compareDecimal('0e9999999999','0'),0);
assert.equal(compareDecimal('-1.25','-1.2'),-1);assert.throws(()=>decimalKey('NaN'));assert.throws(()=>decimalKey('1e-9'));
const values=['1','0.00000001','10','10000000000000001','10000000000000000','100.00000001'];const sorted=[...values].sort(compareDecimal);assert.deepEqual(sorted,['0.00000001','1','10','100.00000001','10000000000000000','10000000000000001']);
console.log('PASS: 9 independent exact decimal display-order assertions; no price calculation or indicator engine');
