FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY .streamlit ./.streamlit
COPY data ./data
COPY valuation ./valuation
COPY pages ./pages
COPY master_launcher.py shared_utils.py ./

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

# The app only reads its own files; yfinance keeps a small cache in the home folder.
RUN useradd --uid 1000 --create-home app
USER app

EXPOSE 8501
CMD ["streamlit", "run", "master_launcher.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true", "--browser.gatherUsageStats=false"]
