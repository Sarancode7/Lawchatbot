# LawChatbot

Short: Multilingual legal chatbot with RAG (Chroma), FIR OCR & summarization, translation, and voice features.

## Contents
- `backend/` — FastAPI backend (RAG, OCR, translation, voice routes)
- `frontend/` — React + Vite chat UI
- `prompts/` — prompt templates used by the system
- `scripts/` — utility scripts (`build_chroma.py`, data prep)
- `samples/` — small sample corpus slice for reproduction
- `assets/` — diagrams & screenshots (png/svg)

---

## Quickstart (local dev)

### Prerequisites
- Python 3.9+ (recommend 3.10)
- Node.js 18+ and npm/yarn
- (Optional) Docker if you plan to containerize
- Ensure you have any required API keys (LLM provider, translation, speech)

### 1. Clone
```bash
git clone https://github.com/Sarancode7/Lawchatbot.git
cd Lawchatbot
