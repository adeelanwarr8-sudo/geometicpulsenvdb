FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    STREAMLIT_THEME_PRIMARY_COLOR="#1f4e79" \
    STREAMLIT_THEME_BACKGROUND_COLOR="#ffffff" \
    STREAMLIT_THEME_SECONDARY_BACKGROUND_COLOR="#f4f6f9" \
    STREAMLIT_THEME_TEXT_COLOR="#1d232b" \
    STREAMLIT_CLIENT_TOOLBAR_MODE="viewer" \
    STREAMLIT_SERVER_MAX_UPLOAD_SIZE=200 \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

RUN useradd -m -u 1000 user
WORKDIR /home/user/app

COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=user . .
USER user

EXPOSE 7860
CMD ["streamlit", "run", "app.py", "--server.port=7860", "--server.address=0.0.0.0", "--server.headless=true"]
