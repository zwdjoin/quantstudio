import { useEffect, useRef, useState } from 'react';
import { CandlestickSeries, HistogramSeries, LineSeries, type IChartApi, type Time } from 'lightweight-charts';
import { ChartContainer } from '../design-system';
import type { MarketBar, MarketDataResult } from '../services/market';

type Props = { rows: MarketBar[]; indicator: string; maPeriod: number; marketMode: 'demo'|'api'; theme: string; securityCode: string; marketData: MarketDataResult|null; lastBar?: MarketBar };

function ema(values:number[],period:number){if(!values.length)return[];const factor=2/(period+1);let current=values[0];return values.map((value,index)=>{current=index?value*factor+current*(1-factor):value;return current;});}
function sma(values:number[],period:number){return values.map((_,index)=>index+1<period?null:values.slice(index+1-period,index+1).reduce((sum,value)=>sum+value,0)/period);}
function rsi(values:number[],period=14){return values.map((_,index)=>{if(index<period)return null;let gain=0,loss=0;for(let i=index-period+1;i<=index;i++){const delta=values[i]-values[i-1];if(delta>0)gain+=delta;else loss-=delta;}return loss===0?100:100-100/(1+gain/loss);});}
function token(name:string,fallback:string){return getComputedStyle(document.documentElement).getPropertyValue(name).trim()||fallback;}

export function MarketChartWorkspace({rows,indicator,maPeriod,marketMode,theme,securityCode,marketData,lastBar}:Props){
  const charts=useRef<Array<IChartApi|null>>([null,null,null,null]);
  const hosts=useRef<Array<HTMLDivElement|null>>([null,null,null,null]);
  const [readyCount,setReadyCount]=useState(0);
  const onReady=(index:number)=>(chart:IChartApi)=>{charts.current[index]=chart;setReadyCount(value=>value+1);};
  const onDispose=(index:number)=>(chart:IChartApi)=>{if(charts.current[index]===chart){charts.current[index]=null;setReadyCount(value=>Math.max(0,value-1));}};
  const onHostReady=(index:number)=>(host:HTMLDivElement)=>{hosts.current[index]=host;};

  useEffect(()=>{
    if(readyCount<4||!rows.length||charts.current.some(chart=>!chart))return;
    const activeCharts=charts.current as IChartApi[];
    const activeHosts=hosts.current;
    const [price,volume,indicatorChart,rsiChart]=activeCharts;
    const seriesByChart:any[][]=[[],[],[],[]];
    const rangeHandlers:Array<((range:any)=>void)|null>=[null,null,null,null];
    const crosshairHandlers:Array<((param:any)=>void)|null>=[null,null,null,null];
    const up=token('--qs-market-up','#ed626b'),down=token('--qs-market-down','#32b992');
    const volumeUp=token('--qs-chart-volume-up',up),volumeDown=token('--qs-chart-volume-down',down);
    const averageColors=[token('--qs-chart-series-2','#e0ad62'),token('--qs-chart-series-1','#6ea8ef'),token('--qs-chart-series-3','#a78bdb'),token('--qs-chart-series-4','#43bda8')];
    const priced=rows.filter((row):row is MarketBar&{close:number;open:number}=>row.close!==null&&row.open!==null);
    const closes=priced.map(row=>row.close);

    const candles=price.addSeries(CandlestickSeries,{upColor:up,downColor:down,wickUpColor:up,wickDownColor:down,borderVisible:false});
    seriesByChart[0].push(candles);
    candles.setData(rows.map(row=>row.status==='SUSPENDED'||row.open===null||row.high===null||row.low===null||row.close===null?{time:row.time}:{time:row.time,open:row.open,high:row.high,low:row.low,close:row.close}));
    if(activeHosts[0])activeHosts[0]!.dataset.candleSeries=JSON.stringify(candles.data());

    [maPeriod,10,20,60].forEach((period,index)=>{
      const line=price.addSeries(LineSeries,{color:averageColors[index],lineWidth:1,priceLineVisible:false,lastValueVisible:false,crosshairMarkerVisible:false});
      seriesByChart[0].push(line);
      const values=sma(closes,period);
      line.setData(priced.flatMap((row,rowIndex)=>values[rowIndex]===null?[]:[{time:row.time,value:values[rowIndex]!}]));
      if(index===0&&activeHosts[0])activeHosts[0]!.dataset.maSeries=JSON.stringify(line.data());
    });
    const indicatorValues=indicator==='EMA'?ema(closes,5):closes.map((_,index)=>index<4?null:closes.slice(index-4,index+1).reduce((sum,value)=>sum+value,0)/5);
    if(indicator==='MA'||indicator==='EMA'){
      const line=price.addSeries(LineSeries,{color:indicator==='MA'?averageColors[0]:averageColors[2],lineWidth:2,priceLineVisible:false});
      seriesByChart[0].push(line);
      line.setData(priced.flatMap((row,index)=>indicatorValues[index]===null?[]:[{time:row.time,value:indicatorValues[index]!}]));
    }

    const volumeSeries=volume.addSeries(HistogramSeries,{priceFormat:{type:'volume'},priceLineVisible:false});
    seriesByChart[1].push(volumeSeries);
    volumeSeries.setData(rows.map(row=>({time:row.time,value:row.volume,color:row.close!==null&&row.open!==null&&row.close>=row.open?volumeUp:volumeDown})));

    let indicatorSeries:any=null;
    if(indicator==='MACD'){
      const fast=ema(closes,12),slow=ema(closes,26),diff=fast.map((value,index)=>value-slow[index]),signal=ema(diff,9);
      const histogram=indicatorChart.addSeries(HistogramSeries,{priceLineVisible:false});
      indicatorSeries=histogram;seriesByChart[2].push(histogram);
      histogram.setData(priced.map((row,index)=>({time:row.time,value:diff[index]-signal[index],color:diff[index]>=signal[index]?up:down})));
    }else if(indicator!=='无'){
      const line=indicatorChart.addSeries(LineSeries,{color:indicator==='RSI'?averageColors[1]:indicator==='EMA'?averageColors[2]:averageColors[0],lineWidth:2,priceLineVisible:false});
      indicatorSeries=line;seriesByChart[2].push(line);
      if(indicator==='RSI'){
        const values=rsi(closes);
        line.setData(priced.flatMap((row,index)=>values[index]===null?[]:[{time:row.time,value:values[index]!}]));
        line.createPriceLine({price:70,color:down,lineStyle:2,axisLabelVisible:true,title:'70'});
        line.createPriceLine({price:30,color:up,lineStyle:2,axisLabelVisible:true,title:'30'});
      }else line.setData(priced.flatMap((row,index)=>indicatorValues[index]===null?[]:[{time:row.time,value:indicatorValues[index]!}]));
    }
    const rsiLine=rsiChart.addSeries(LineSeries,{color:averageColors[0],lineWidth:1,priceLineVisible:false});
    seriesByChart[3].push(rsiLine);
    const rsiValues=rsi(closes);
    rsiLine.setData(priced.flatMap((row,index)=>rsiValues[index]===null?[]:[{time:row.time,value:rsiValues[index]!}]));
    if(activeHosts[3])activeHosts[3]!.dataset.rsiSeries=JSON.stringify(rsiLine.data());
    rsiLine.createPriceLine({price:70,color:down,lineStyle:2});
    rsiLine.createPriceLine({price:30,color:up,lineStyle:2});

    activeCharts.forEach(chart=>chart.timeScale().fitContent());
    let rangeSync=false;
    activeCharts.forEach((chart,index)=>{
      const handler=(range:any)=>{
        if(range&&activeHosts[index])activeHosts[index]!.dataset.visibleRange=JSON.stringify(range);
        if(!range||rangeSync)return;
        rangeSync=true;
        activeCharts.forEach((other,targetIndex)=>{
          if(other!==chart){try{other.timeScale().setVisibleLogicalRange(range);}catch{/* disposing */}}
          if(activeHosts[targetIndex])activeHosts[targetIndex]!.dataset.visibleRange=JSON.stringify(range);
        });
        rangeSync=false;
      };
      rangeHandlers[index]=handler;chart.timeScale().subscribeVisibleLogicalRangeChange(handler);
    });
    const initialRange=price.timeScale().getVisibleLogicalRange();
    if(initialRange)activeHosts.forEach(host=>{if(host)host.dataset.visibleRange=JSON.stringify(initialRange);});

    let crosshairSync=false;
    const targets=[candles,volumeSeries,indicatorSeries,rsiLine];
    activeCharts.forEach((chart,index)=>{
      const handler=(param:any)=>{
        if(crosshairSync)return;
        crosshairSync=true;
        activeHosts.forEach(host=>{if(host)host.dataset.crosshairTime=String(param.time||'');});
        activeCharts.forEach((other,targetIndex)=>{
          if(other===chart)return;
          const series=targets[targetIndex],rowIndex=rows.findIndex(row=>row.time===param.time);
          if(!param.time||rowIndex<0||!series){try{other.clearCrosshairPosition();}catch{/* disposing */}return;}
          const point=series.data().find((item:any)=>item.time===param.time);
          const value=point&&('value'in point?point.value:'close'in point?point.close:null);
          if(value!==null&&value!==undefined){try{other.setCrosshairPosition(value,param.time as Time,series);}catch{/* disposing */}}
        });
        crosshairSync=false;
      };
      crosshairHandlers[index]=handler;chart.subscribeCrosshairMove(handler);
    });

    return ()=>{
      activeCharts.forEach((chart,index)=>{
        try{
          if(rangeHandlers[index])chart.timeScale().unsubscribeVisibleLogicalRangeChange(rangeHandlers[index]!);
          if(crosshairHandlers[index])chart.unsubscribeCrosshairMove(crosshairHandlers[index]!);
          seriesByChart[index].forEach(series=>chart.removeSeries(series));
        }catch{/* ChartContainer may already have disposed the chart. */}
      });
    };
  },[readyCount,rows,indicator,maPeriod,theme,marketMode]);

  return <>
    <div className="market-subchart price-subchart">
      <header><b>{securityCode} · K 线　<span className="market-ma-legend">MA{maPeriod}　MA10　MA20　MA60</span></b><span>{lastBar?.close??'—'}　{lastBar?.time||''}</span></header>
      <ChartContainer ariaLabel={`${marketMode==='api'?'API':'DEMO'} K线主图与 MA${maPeriod} MA10 MA20 MA60 均线`} testId="market-price-chart" hostClassName="subchart-host" className="market-chart-frame" height="100%" onReady={onReady(0)} onDispose={onDispose(0)} onHostReady={onHostReady(0)}/>
    </div>
    <div className="market-subchart volume-subchart">
      <header><b>成交量 · 股</b><span>{marketData?.source} · {marketData?.version}</span></header>
      <ChartContainer ariaLabel="成交量图" testId="market-volume-chart" hostClassName="subchart-host" className="market-chart-frame" height="100%" onReady={onReady(1)} onDispose={onDispose(1)} onHostReady={onHostReady(1)}/>
    </div>
    <div className="market-subchart indicator-subchart">
      <header><b>{indicator} 技术指标</b><span>{indicator==='MACD'?'12 / 26 / 9':indicator==='RSI'?'周期 14 · 阈值 30 / 70':`周期 ${indicator==='MA'?maPeriod:5}`}</span></header>
      <ChartContainer ariaLabel={`${marketMode==='api'?'API':'DEMO'} ${indicator} 独立指标图`} testId="market-indicator-chart" hostClassName="subchart-host" className="market-chart-frame" height="100%" onReady={onReady(2)} onDispose={onDispose(2)} onHostReady={onHostReady(2)}/>
    </div>
    <div className="market-subchart rsi-subchart">
      <header><b>RSI(14)</b><span>30 / 70</span></header>
      <ChartContainer ariaLabel="RSI 同步子图" testId="market-rsi-chart" hostClassName="subchart-host" className="market-chart-frame" height="100%" onReady={onReady(3)} onDispose={onDispose(3)} onHostReady={onHostReady(3)}/>
    </div>
  </>;
}
