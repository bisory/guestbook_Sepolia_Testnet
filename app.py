import streamlit as st
import json
import os
from datetime import datetime
from dotenv import load_dotenv
from web3 import Web3
from web3.middleware import ExtraDataToPOAMiddleware

# 설정 로드
load_dotenv()

st.set_page_config(page_title="EtherLog", page_icon="📜", layout="centered")

# --- Web3 초기화 ---
@st.cache_resource
def init_web3():
    rpc_url = os.environ.get("WEB3_PROVIDER_URI")
    if not rpc_url:
        return None
    w3 = Web3(Web3.HTTPProvider(rpc_url))
    w3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)
    return w3

w3 = init_web3()

def load_contract_info():
    try:
        with open("contract_info.json", "r", encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return None

contract_info = load_contract_info()

# --- UI 레이아웃 시작 ---
st.title("📜 EtherLog (탈중앙화 방명록)")
st.caption("블록체인(Sepolia)에 여러분의 기록을 영구적으로 남겨보세요!")

# 상태 체크
if not w3 or not w3.is_connected():
    st.error("❌ Web3 연결 실패: .env 파일의 WEB3_PROVIDER_URI를 확인하세요.")
    st.stop()

if not contract_info:
    st.error("❌ 컨트랙트 정보 없음: 먼저 `python deploy.py`를 실행하여 컨트랙트를 배포하세요.")
    st.stop()

# 컨트랙트 객체 생성
contract_address = contract_info['address']
abi = contract_info['abi']
contract = w3.eth.contract(address=contract_address, abi=abi)

st.success(f"✅ Sepolia Network 연동 완료 (Contract: `{contract_address}`)")

# --- 사이드바: 지갑 설정 ---
st.sidebar.header("🔑 지갑 설정")
st.sidebar.info("방명록을 작성하려면 Sepolia 테스트 ETH가 필요합니다.")
user_private_key = st.sidebar.text_input(
    "개인키 (Private Key)",
    value=os.environ.get("PRIVATE_KEY", ""),
    type="password",
    help="0x 없이 입력하세요. (.env에 시크릿 키가 있으면 자동 로드됩니다.)"
)

try:
    if user_private_key:
        account = w3.eth.account.from_key(user_private_key)
        balance = w3.eth.get_balance(account.address)
        st.sidebar.success(f"연결된 계정: `{account.address[:6]}...{account.address[-4:]}`")
        st.sidebar.text(f"잔고: {w3.from_wei(balance, 'ether'):.4f} ETH")
    else:
        account = None
        st.sidebar.warning("개인키를 입력해주세요.")
except Exception as e:
    account = None
    st.sidebar.error("유효하지 않은 개인키입니다.")


# --- 메인 영역: 방명록 작성 (Write) ---
st.subheader("🖋️ 방명록 쓰기")
with st.form("write_form"):
    nickname = st.text_input("닉네임", max_chars=20)
    message = st.text_area("메시지 (블록체인에 영구 기록됩니다)", max_chars=200)
    tip_amount = st.number_input("주인장에게 팁 보내기 (단위: ETH, 선택항목)", min_value=0.0, step=0.001, format="%.4f")
    
    submit_button = st.form_submit_button("블록체인에 기록하기")

    if submit_button:
        if not account:
            st.error("먼저 사이드바에 개인키를 입력해주세요.")
        elif not nickname or not message:
            st.warning("닉네임과 메시지를 모두 입력해주세요.")
        else:
            try:
                # 트랜잭션 구성
                tip_wei = w3.to_wei(tip_amount, "ether")
                nonce = w3.eth.get_transaction_count(account.address)
                
                tx = contract.functions.addEntry(nickname, message).build_transaction({
                    "chainId": w3.eth.chain_id,
                    "gasPrice": w3.eth.gas_price,
                    "from": account.address,
                    "nonce": nonce,
                    "value": tip_wei
                })
                
                # 서명 및 전송
                with st.spinner("트랜잭션 서명 및 네트워크 전송 중... (조금 오래 걸립니다)"):
                    signed_tx = w3.eth.account.sign_transaction(tx, private_key=user_private_key)
                    tx_hash = w3.eth.send_raw_transaction(signed_tx.raw_transaction)
                    
                    st.info(f"트랜잭션이 전송되었습니다. 대기 중... Hash: `{w3.to_hex(tx_hash)}`")
                    receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
                    
                st.success("✅ 방명록이 블록체인에 성공적으로 기록되었습니다!")
                st.balloons()
            except Exception as e:
                st.error(f"트랜잭션 실패: {e}")

st.divider()

# --- 하단 영역: 방명록 조회 (Read) ---
st.subheader("📚 블록체인 방명록 (최신순)")

if st.button("새로고침 🔄"):
    st.rerun()

try:
    with st.spinner("블록체인에서 기록을 불러오는 중..."):
         entries = contract.functions.getEntries().call()
    
    if not entries:
        st.info("아직 작성된 방명록이 없습니다. 첫 번째 주인공이 되어보세요!")
    else:
        # 최신순으로 정렬 (역순)
        for i, entry in enumerate(reversed(entries)):
            author = entry[0]
            nick = entry[1]
            msg = entry[2]
            timestamp = entry[3]
            donation = entry[4]
            
            dt = datetime.fromtimestamp(timestamp).strftime('%Y-%m-%d %H:%M:%S')
            d_eth = w3.from_wei(donation, 'ether')
            
            with st.container(border=True):
                st.markdown(f"**{nick}** ({author[:6]}...{author[-4:]}) - {dt}")
                st.write(f"💬 {msg}")
                if donation > 0:
                    st.caption(f"🎁 {d_eth} ETH 팁을 남겼습니다!")
except Exception as e:
    st.error(f"데이터를 불러오는 중 오류 발생: {e}")
