# The web page for Cloud Run: answers from Groq, search runs in the container.
# Build from a folder where `rebate-rag ingest` has run: the index is copied in as it is.
FROM python:3.12-slim

ENV HF_HOME=/opt/models PYTHONPATH=/srv/src PYTHONUNBUFFERED=1
WORKDIR /srv

# Install the locked versions, but take the CPU build of torch: the default one carries GPU
# libraries several gigabytes in size.
COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv==0.13.13 \
 && uv export --locked --no-dev --no-emit-project --no-hashes > all.txt \
 && grep -E '^torch==' all.txt | cut -d' ' -f1 > torch.txt \
 && grep -v -E '^(torch|nvidia-|cuda-|triton)' all.txt > rest.txt \
 && uv pip install --system --no-cache --no-deps -r torch.txt --index-url https://download.pytorch.org/whl/cpu \
 && uv pip install --system --no-cache --no-deps -r rest.txt \
 && rm all.txt torch.txt rest.txt

COPY config config
RUN python -c "import yaml; from sentence_transformers import SentenceTransformer; \
SentenceTransformer(yaml.safe_load(open('config/default.yaml'))['models']['embedding'])"

COPY src src
COPY app app
COPY prompts prompts
COPY data/programs data/programs
COPY data/sources.yaml data/sources.yaml
COPY data/index data/index

# Set after the download above: from here on the model is read from the image only.
ENV HF_HUB_OFFLINE=1 REBATE_RAG_MODELS__LLM_PROVIDER=groq
RUN useradd --create-home app && chown -R app data/index
USER app

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
