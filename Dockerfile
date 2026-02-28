# Render.com optimized Dockerfile
# Uses pre-built Chrome image — much faster and more reliable

FROM seleniumhq/standalone-chrome:latest

# Switch to root to install Python
USER root

# Install Python
RUN apt-get update && apt-get install -y \
    python3 \
    python3-pip \
    python3-dev \
    --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

# Make python3 default
RUN ln -sf /usr/bin/python3 /usr/bin/python

# Set working directory
WORKDIR /app

# Copy and install requirements
COPY requirements.txt .
RUN pip3 install --no-cache-dir -r requirements.txt --break-system-packages

# Copy bot script
COPY bms_ticket_checker.py .

# Set environment variables for Chrome
ENV DISPLAY=:99
ENV CHROME_BIN=/usr/bin/google-chrome
ENV CHROMEDRIVER_PATH=/usr/bin/chromedriver

# Run bot
CMD ["python3", "-u", "bms_ticket_checker.py"]
