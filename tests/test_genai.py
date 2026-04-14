import os
from google import genai
from pydantic import BaseModel

class Result(BaseModel):
    value: int

client = genai.Client(api_key=os.environ.get("GOOGLE_API_KEY", "dummy"))
print("Client initialized")
