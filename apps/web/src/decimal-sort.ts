// Exact display ordering of backend-validated decimal texts, at the dataset contract's scale (8).
// Does not produce prices or indicators. Null remains missing, ordered before known values.
export function decimalKey(value: string | null): bigint | null {
 if(value===null)return null;
 const match=value.trim().match(/^([+-]?)(\d+)(?:\.(\d*))?(?:[eE]([+-]?\d+))?$/);
 if(!match)throw Error('Invalid decimal display input');
 const digits=BigInt(match[2]+(match[3]||''));if(digits===0n)return 0n;
 const exponent=8+Number(match[4]||0)-(match[3]?.length||0);
 if(!Number.isSafeInteger(exponent)||exponent<0||exponent>40)throw Error('Decimal display scale');
 return (match[1]==='-'?-1n:1n)*digits*(10n**BigInt(exponent));
}
export function compareDecimal(a:string|null,b:string|null):number {
 const x=decimalKey(a),y=decimalKey(b);if(x===y)return 0;if(x===null)return -1;if(y===null)return 1;return x<y?-1:1;
}
export function compareKeys(x:bigint|null,y:bigint|null):number {
 if(x===y)return 0;if(x===null)return -1;if(y===null)return 1;return x<y?-1:1;
}
export function prepareQuoteRows<T extends Record<string,any>>(rows:T[]) {
 return rows.map(row=>({...row,sortKeys:Object.fromEntries(['close','volume','turnover','history_count'].map(k=>[k,decimalKey(row[k]===null?null:String(row[k]))]))}));
}
