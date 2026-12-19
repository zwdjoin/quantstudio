import React from 'react';
import {createRoot} from 'react-dom/client';
function App(){return <main style={{fontFamily:'sans-serif',padding:32}}><h1>PFRT MVP</h1><p>工程初始化评审版</p><p>业务模块尚未启用，真实数据供应商验证待完成。</p></main>}
createRoot(document.getElementById('root')!).render(<App/>);
