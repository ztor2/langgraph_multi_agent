FROM python:3.11-slim

# Install system dependencies for Playwright and other tools
RUN apt-get update && \
    apt-get install -y \
    poppler-utils \
    wget \
    gnupg \
    ca-certificates \
    fonts-liberation \
    libasound2 \
    libatk-bridge2.0-0 \
    libatk1.0-0 \
    libatspi2.0-0 \
    libcups2 \
    libdbus-1-3 \
    libdrm2 \
    libgbm1 \
    libgtk-3-0 \
    libnspr4 \
    libnss3 \
    libwayland-client0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxkbcommon0 \
    libxrandr2 \
    xdg-utils && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

WORKDIR /code

ARG DB_URL
ARG ENVIRONMENT

ENV DB_URL=$DB_URL
ENV ENVIRONMENT=$ENVIRONMENT

# Copy dependency files
COPY pyproject.toml uv.lock ./

# Create virtual environment and install dependencies
RUN uv sync --no-dev --frozen

# Install Playwright browsers (chromium only for headless scraping)
# --with-deps automatically installs all required system dependencies
RUN uv run playwright install --with-deps chromium

# Verify Playwright installation
RUN uv run python -c "from playwright.sync_api import sync_playwright; print('Playwright installation verified successfully')"

COPY api ./api

# Use uv run to execute the application
ENTRYPOINT ["uv", "run", "gunicorn", "api.main:create_app", "--timeout", "1800", "--workers", "4", "--worker-class", "uvicorn.workers.UvicornWorker", "--bind", "0.0.0.0:80"]
