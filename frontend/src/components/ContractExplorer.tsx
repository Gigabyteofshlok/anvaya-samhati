import {useState} from 'react'
import {useQuery} from '@tanstack/react-query'
import api from '../lib/api'

type Operation = 'grant' | 'revoke' | 'anchor'
type Tx = {id:string, operation:Operation, status:string, tx_hash:string|null, block_number:number|null, expiry:number}

export default function ContractExplorer() {
  const [result,setResult] = useState('')
  const [busy,setBusy] = useState(false)
  const query = useQuery({queryKey:['local-evm'],queryFn:async()=>(await api.get('/evm/status')).data,refetchInterval:15000})
  const state=query.data
  async function action(work:()=>Promise<unknown>) {
    setBusy(true)
    try {setResult(JSON.stringify(await work(),null,2));await query.refetch()}
    catch(e:any){setResult(e.response?.data?.detail || e.message)}
    finally{setBusy(false)}
  }
  function send(operation:Operation, previous?:Tx) {
    return action(async()=>(await api.post('/evm/transactions',{operation,key:previous?.id??crypto.randomUUID(),
      expiry:previous?.expiry??(operation==='grant'?Math.floor(Date.now()/1000)+3600:0)})).data)
  }
  return <section className="card p-5 space-y-3"><h2 className="text-xl font-bold">Blockchain &amp; Smart Contract</h2>
    {query.isError?<p>Local deployment metadata unavailable.</p>:!state?<p>Loading contract…</p>:<>
    <p>{state.name} · Local Hardhat · {state.online?'Connected':'Offline'} · Network {state.chainId}</p>
    <code className="break-all">{state.address}</code>
    <p>Latest block {state.latestBlock??'unavailable'} · Anchored documents {state.anchorCount??'unavailable'}</p>
    <p>Synthetic patient {state.patient} · Clinical note · Consent {state.online?(state.consent?'active':'inactive'):'unavailable'}</p>
    <p className="text-xs">Demo wallets are operated locally. A grant authorizes the enrolled doctor for one hour.</p>
    <div className="flex flex-wrap gap-2">{(['grant','anchor','revoke'] as const).map((op,i)=><button className="btn-primary" disabled={busy} key={op} onClick={()=>send(op)}>{['Grant consent','Anchor medical record','Revoke consent'][i]}</button>)}
    {[false,true].map(modified=><button className="btn-secondary" disabled={busy||!state.online} key={String(modified)} onClick={()=>action(async()=>(await api.get('/evm/verify',{params:{modified_copy:modified}})).data)}>{modified?'Check modified copy':'Verify stored document'}</button>)}</div>
    <table className="w-full text-sm"><thead><tr>{['Operation','Transaction','Block','Status',''].map((h,i)=><th className="text-left" key={i}>{h}</th>)}</tr></thead>
    <tbody>{state.transactions.map((tx:Tx)=><tr key={tx.id}><td>{tx.operation}</td><td><button title={tx.tx_hash??tx.id} onClick={()=>action(async()=>(await api.get('/evm/transactions/'+tx.id)).data)}>{tx.tx_hash?.slice(0,14)??'Details'}…</button></td><td>{tx.block_number??'—'}</td><td>{tx.status}</td><td>{tx.status==='PENDING'&&<button disabled={busy} onClick={()=>send(tx.operation,tx)}>Retry</button>}</td></tr>)}</tbody></table></>}
    {result&&<pre aria-live="polite" className="text-xs overflow-auto bg-slate-50 p-3">{result}</pre>}
  </section>
}
