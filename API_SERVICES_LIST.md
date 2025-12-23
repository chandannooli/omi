# API Services Used in OMI Project

## 1. Speech-to-Text (STT) Services

### Deepgram
- **Purpose**: Primary STT service for real-time transcription
- **Usage**: Streaming transcription with speaker diarization
- **Models**: Nova-3, Nova-2
- **Features**: Multi-language support, speaker diarization, keyword detection
- **API Key**: `DEEPGRAM_API_KEY`
- **Location**: `backend/utils/stt/streaming.py`

### Soniox
- **Purpose**: Alternative STT service for transcription
- **Usage**: Real-time streaming transcription (WebSocket)
- **Model**: `stt-rt-preview`
- **Features**: Speaker tags, speaker identification (English only, 16kHz)
- **API Key**: `SONIOX_API_KEY`
- **Location**: `backend/utils/stt/soniox_util.py`, `backend/utils/stt/streaming.py`

### Speechmatics
- **Purpose**: Alternative STT service
- **Usage**: Transcription service
- **API Key**: `SPEECHMATICS_API_KEY`
- **Location**: `backend/utils/stt/streaming.py`

### Fal.ai (WhisperX)
- **Purpose**: Pre-recorded audio transcription with diarization
- **Usage**: Post-processing transcription for uploaded audio files
- **Model**: `fal-ai/whisper` (version 3)
- **Features**: Word-level diarization, language detection
- **Location**: `backend/utils/stt/pre_recorded.py`

---

## 2. Large Language Model (LLM) Services

### OpenAI
- **Purpose**: Primary LLM provider for conversation processing, summarization, embeddings
- **Models Used**:
  - `gpt-4.1-mini` - General lightweight tasks
  - `gpt-4.1` - Medium complexity tasks
  - `gpt-5.1` - High complexity and agentic workflows
  - `o1-preview` - Large reasoning tasks
  - `o4-mini` - High-performance tasks
  - `text-embedding-3-large` - Text embeddings for semantic search
- **Usage**: 
  - Conversation summarization
  - Structured data extraction
  - Chat/completion
  - Embeddings for RAG
- **API Key**: `OPENAI_API_KEY`
- **Location**: `backend/utils/llm/clients.py`

### OpenRouter
- **Purpose**: Access to multiple LLM providers via unified API
- **Models Used**:
  - `google/gemini-flash-1.5-8b` - Persona/chat mini model
  - `anthropic/claude-3.5-sonnet` - Persona/chat medium model
- **Usage**: Alternative LLM models for chat/persona features
- **API Key**: `OPENROUTER_API_KEY`
- **Location**: `backend/utils/llm/clients.py`

### Groq
- **Purpose**: Fast LLM inference (mentioned in codebase)
- **Package**: `groq==0.9.0`
- **Location**: `requirements.txt`, `backend/utils/conversations/postprocess_conversation.py`

---

## 3. Vector Database & Speaker Identification

### Pinecone
- **Purpose**: Vector database for speaker voice embeddings
- **Usage**: 
  - Store speaker voice embeddings for identification
  - Similarity search for speaker matching
  - User-isolated namespaces
- **API Key**: `PINECONE_API_KEY`
- **Environment**: `PINECONE_ENVIRONMENT` (default: us-east-1)
- **Location**: `backend/utils/speaker_identification.py`

### Pyannote.audio (Hugging Face)
- **Purpose**: Speaker diarization and voice embedding extraction
- **Usage**: Extract speaker embeddings from audio for identification
- **Model**: Pyannote speaker embedding model
- **API Key**: `HUGGINGFACE_TOKEN`
- **Location**: `backend/utils/speaker_identification.py`

---

## 4. Database & Storage Services

### Firebase / Google Cloud Firestore
- **Purpose**: Primary NoSQL database
- **Usage**: 
  - User data
  - Conversations
  - Person profiles
  - Speaker shares
  - App configurations
- **Package**: `firebase-admin`, `google-cloud-firestore`
- **Location**: `backend/database/`, `backend/main.py`

### Google Cloud Storage
- **Purpose**: Audio file storage
- **Usage**: Store conversation audio files
- **Package**: `google-cloud-storage`
- **Location**: `backend/utils/`, `backend/routers/transcribe.py`

### Redis
- **Purpose**: Caching and rate limiting
- **Usage**: 
  - Cache shared speakers
  - Rate limiting
  - Temporary data storage
- **Package**: `redis==5.0.8`
- **URL**: `REDIS_URL`
- **Location**: `backend/database/redis_db.py`

### Neo4j
- **Purpose**: Graph database (installed but usage unclear)
- **Package**: `neo4j==5.23.1`
- **Location**: `requirements.txt`

---

## 5. Payment Processing

### Stripe
- **Purpose**: Payment processing and subscriptions
- **Usage**: 
  - Product/price creation
  - Subscription management
  - Payment intents
  - Webhooks
- **API Keys**: 
  - `STRIPE_API_KEY`
  - `STRIPE_WEBHOOK_SECRET`
  - `STRIPE_CONNECT_WEBHOOK_SECRET`
- **Location**: `backend/utils/stripe.py`, `backend/routers/payment.py`

---

## 6. Translation Services

### Google Cloud Translate
- **Purpose**: Text translation
- **Usage**: Translate conversation transcripts
- **Package**: `google-cloud-translate==3.20.2`
- **Location**: `backend/utils/translation.py`

---

## 7. Analytics & Monitoring

### PostHog
- **Purpose**: Product analytics
- **Package**: `posthog==3.5.2`
- **Location**: `requirements.txt`

### LangSmith
- **Purpose**: LLM observability and monitoring
- **Package**: `langsmith==0.4.37`
- **Location**: `requirements.txt`

---

## 8. Search & Retrieval

### Typesense
- **Purpose**: Search engine (installed but usage unclear)
- **Package**: `typesense==0.21.0`
- **Location**: `requirements.txt`

---

## 9. Workflow Orchestration

### LangGraph
- **Purpose**: LLM workflow orchestration
- **Usage**: Agent workflows, conversation processing pipelines
- **Package**: `langgraph==0.6.10`, `langgraph-checkpoint==2.1.2`
- **Location**: `backend/routers/workflow.py`

### LangChain
- **Purpose**: LLM framework and tooling
- **Usage**: 
  - LLM chains
  - Tool integration
  - RAG pipelines
- **Packages**: 
  - `langchain==0.3.27`
  - `langchain-community==0.3.31`
  - `langchain-core==0.3.79`
  - `langchain-openai==0.3.35`
  - `langchain-pinecone==0.2.12`
- **Location**: Throughout codebase

---

## 10. Authentication & OAuth

### Firebase Auth
- **Purpose**: User authentication
- **Usage**: User sign-in, token verification
- **Package**: `firebase-admin`
- **Location**: `backend/routers/auth.py`, `backend/utils/other/endpoints.py`

### Google Sign-In
- **Purpose**: OAuth authentication
- **Location**: `backend/routers/oauth.py`

---

## 11. Other Services

### AssemblyAI
- **Purpose**: STT service (installed but usage unclear)
- **Package**: `assemblyai==0.33.0`
- **Location**: `requirements.txt`

### Modal
- **Purpose**: Serverless compute platform
- **Usage**: Background jobs, async processing
- **Package**: `modal==0.64.7`
- **Location**: `backend/modal/`, `backend/main.py`

---

## Environment Variables Summary

Required API Keys:
- `DEEPGRAM_API_KEY` - STT transcription
- `SONIOX_API_KEY` - STT transcription (alternative)
- `SPEECHMATICS_API_KEY` - STT transcription (alternative)
- `OPENAI_API_KEY` - LLM and embeddings
- `OPENROUTER_API_KEY` - Alternative LLM models
- `PINECONE_API_KEY` - Vector database
- `HUGGINGFACE_TOKEN` - Speaker embedding models
- `STRIPE_API_KEY` - Payments
- `STRIPE_WEBHOOK_SECRET` - Payment webhooks
- `STRIPE_CONNECT_WEBHOOK_SECRET` - Connect webhooks
- `REDIS_URL` - Caching
- `ENCRYPTION_SECRET` - Data encryption
- `GOOGLE_API_KEY` - Google services (optional)
- `SERVICE_ACCOUNT_JSON` - Firebase service account

---

## Cost Considerations

**High-Cost Services:**
1. **OpenAI** - LLM calls, embeddings (can be expensive with high usage)
2. **Deepgram/Soniox/Speechmatics** - Per-minute transcription costs
3. **Pinecone** - Vector database storage and queries
4. **Stripe** - Transaction fees (percentage-based)

**Medium-Cost Services:**
1. **Google Cloud** - Storage and Firestore (usage-based)
2. **Redis** - Hosting costs
3. **OpenRouter** - Per-token pricing

**Low-Cost Services:**
1. **Hugging Face** - Model downloads (mostly free)
2. **PostHog** - Analytics (free tier available)


