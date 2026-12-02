import {create} from "zustand";
export type Json=null|boolean|number|string|Json[]|{[key:string]:Json};
export type Obj={ [key:string]:Json };
export type Schema={type:string;properties?:Record<string,Schema>;required?:string[];items?:Schema;additionalProperties?:Schema|boolean};
export type Action={name:string;description:string;inputSchema:Schema};
export type CatalogRow={symbol:string;basis:string;as_of:string;last_bar:string;source:string;bars:number;coverage_status:string;dataset_version:string};
export type Session={token:string;actions:Action[]};
export const object=(v:unknown):Obj=>v!==null&&typeof v==="object"&&!Array.isArray(v)?v as Obj:{};
export const array=(v:unknown):Obj[]=>Array.isArray(v)?v.filter(x=>x!==null&&typeof x==="object"&&!Array.isArray(x)) as Obj[]:[];
async function json<T>(r:Response):Promise<T>{const x=await r.json();if(!r.ok)throw Error(x.error||"请求失败");return x as T}
export async function session():Promise<Session>{
 const s=await json<{token:string}>(await fetch("/api/session",{cache:"no-store"}));
 const c=await json<{actions:Action[]}>(await fetch("/api/contracts",{cache:"no-store"}));
 return {token:s.token,actions:c.actions};
}
export async function call(token:string,action:string,args:Obj,signal?:AbortSignal):Promise<Json>{
 return json(await fetch("/api/action",{method:"POST",headers:{"Content-Type":"application/json","X-AlphaStock-Token":token},body:JSON.stringify({action,args}),signal}));
}
type View={action:string;ticker:string;asof:string;basis:string;benchmark:string;filter:string;
 select:(action:string)=>void;set:(key:"ticker"|"asof"|"basis"|"benchmark"|"filter",v:string)=>void;initialize:(row?:CatalogRow)=>void};
export const useView=create<View>(set=>({action:"catalog",ticker:"",asof:"",basis:"hfq",benchmark:"",filter:"",
 select:action=>set({action}),set:(key,v)=>set({[key]:v}),initialize:row=>set(state=>row&&!state.ticker?{ticker:row.symbol,asof:row.as_of,basis:row.basis}:{})}));
export function download(action:string,result:Json){const url=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)],{type:"application/json"}));const a=document.createElement("a");a.href=url;a.download=action+".json";a.click();URL.revokeObjectURL(url)}
