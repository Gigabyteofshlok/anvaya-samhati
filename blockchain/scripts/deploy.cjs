const {JsonRpcProvider,ContractFactory,keccak256}=require("ethers");
const fs=require("node:fs");
(async()=>{
const artifact=require("../artifacts/HealthcareConsent.json");
const provider=new JsonRpcProvider("http://127.0.0.1:8545");
if((await provider.getNetwork()).chainId!==31337n)throw Error("Expected local chain 31337");
const contract=await new ContractFactory(artifact.abi,artifact.bytecode,await provider.getSigner(0)).deploy();
const receipt=await contract.deploymentTransaction().wait();
const address=await contract.getAddress(), code=await provider.getCode(address);
let normalized=code.slice(2);
for(const refs of Object.values(artifact.immutables))for(const {start,length} of refs)normalized=normalized.slice(0,start*2)+"00".repeat(length)+normalized.slice((start+length)*2);
if(normalized!==artifact.runtime||receipt.status!==1)throw Error("Deployment bytecode mismatch");
const data={name:artifact.name,chainId:31337,address,transaction:receipt.hash,block:receipt.blockNumber,blockHash:receipt.blockHash,codeHash:keccak256(code),compiler:artifact.compiler};
fs.writeFileSync("deployment.local.json",JSON.stringify(data,null,2));console.log(data);
})().catch(e=>{console.error(e);process.exitCode=1});
