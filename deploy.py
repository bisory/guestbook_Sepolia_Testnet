import os
import json
from dotenv import load_dotenv
from web3 import Web3
from web3.middleware import ExtraDataToPOAMiddleware
import solcx

# .env 로드
load_dotenv()

def compile_source_file(file_path):
    print(f"[{file_path}] 컴파일 중...")
    with open(file_path, 'r', encoding='utf-8') as f:
        source = f.read()

    # solcx 컴파일을 위한 버전 설치 (초기 1회 자동 설치)
    solcx.install_solc('0.8.19')

    compiled_sol = solcx.compile_standard(
        {
            "language": "Solidity",
            "sources": {
                "EtherLog.sol": {
                    "content": source
                }
            },
            "settings": {
                "outputSelection": {
                    "*": {
                        "*": ["abi", "metadata", "evm.bytecode", "evm.sourceMap"]
                    }
                }
            }
        },
        solc_version="0.8.19"
    )

    return compiled_sol

def deploy_contract():
    rpc_url = os.environ.get("WEB3_PROVIDER_URI")
    private_key = os.environ.get("PRIVATE_KEY")
    
    if not rpc_url or not private_key:
        print("에러: .env 파일에 WEB3_PROVIDER_URI와 PRIVATE_KEY를 설정해주세요.")
        return

    # Web3 연결
    w3 = Web3(Web3.HTTPProvider(rpc_url))
    w3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0) # Sepolia 대응

    if not w3.is_connected():
        print("에러: Web3 Provider에 연결할 수 없습니다.")
        return
        
    account = w3.eth.account.from_key(private_key)
    print(f"배포자 주소: {account.address}")
    balance = w3.eth.get_balance(account.address)
    print(f"잔고: {w3.from_wei(balance, 'ether')} ETH")
    
    if balance == 0:
         print("에러: 잔고가 없습니다. Sepolia Faucet에서 ETH를 받아주세요.")
         return

    # 컴파일
    compiled_sol = compile_source_file("contracts/EtherLog.sol")

    # Bytecode, ABI 추출
    bytecode = compiled_sol['contracts']['EtherLog.sol']['EtherLog']['evm']['bytecode']['object']
    abi = compiled_sol['contracts']['EtherLog.sol']['EtherLog']['abi']

    # Contract 객체 생성
    EtherLog = w3.eth.contract(abi=abi, bytecode=bytecode)

    # 트랜잭션 빌드 (가스 한도 설정)
    nonce = w3.eth.get_transaction_count(account.address)
    transaction = EtherLog.constructor().build_transaction({
        "chainId": w3.eth.chain_id,
        "gasPrice": w3.eth.gas_price,
        "from": account.address,
        "nonce": nonce
    })

    # 트랜잭션 서명 및 전송
    print("스마트 컨트랙트 배포 중...")
    signed_txn = w3.eth.account.sign_transaction(transaction, private_key=private_key)
    tx_hash = w3.eth.send_raw_transaction(signed_txn.raw_transaction)
    print(f"트랜잭션 대기 중... Hash: {w3.to_hex(tx_hash)}")
    
    tx_receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
    contract_address = tx_receipt.contractAddress
    print(f"컨트랙트 배포 완료! 주소: {contract_address}")

    # 프론트엔드용 JSON 데이터 저장
    contract_info = {
        "address": contract_address,
        "abi": abi
    }
    
    with open("contract_info.json", "w", encoding='utf-8') as f:
        json.dump(contract_info, f, indent=4)
        
    print("contract_info.json 파일이 생성되었습니다. (app.py에서 사용)")

if __name__ == "__main__":
    deploy_contract()
