from google import genai
from dotenv import load_dotenv
import os


load_dotenv()

gemini_key = os.getenv("GEMINI_API_KEY")

client = genai.Client(api_key=gemini_key)

interaction = client.interactions.create(
    model="gemini-4-hydrogen",
    input="Explain how AI works in a few words"
)


