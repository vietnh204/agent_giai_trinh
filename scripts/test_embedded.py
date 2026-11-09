import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
# 1. Chuẩn hóa Base URL
raw_base_url = os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com").rstrip("/")
base_url = raw_base_url if raw_base_url.endswith("/v1") else f"{raw_base_url}/v1"

client = OpenAI(
    api_key=os.getenv("NVIDIA_API_KEY"),
    base_url=base_url
)

model_name = os.getenv("NIM_MODEL_EMBED", "nemotron-3.5-embed-8b")

print(f"--> Đang kiểm tra kết nối tới: {base_url}")
print(f"--> Đang test model: {model_name}")

# Test 1: Payload cơ bản chuẩn OpenAI
try:
    res = client.embeddings.create(
        model=model_name,
        input=["Kiểm tra kết nối embedding"],
        encoding_format="float"
    )
    print("Thành công (Payload chuẩn OpenAI)! Vector dimension:", len(res.data[0].embedding))
except Exception as e:
    print("\n[!] Thất bại với payload cơ bản:")
    print(e)

# Test 2: Thử kèm extra_body nếu model yêu cầu input_type
try:
    res = client.embeddings.create(
        model=model_name,
        input=["Kiểm tra kết nối embedding"],
        encoding_format="float",
        extra_body={"input_type": "query"}
    )
    print("Thành công với extra_body input_type!")
except Exception as e:
    print("\n[!] Thất bại với extra_body:")
    print(e)