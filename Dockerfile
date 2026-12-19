FROM python:3.13-slim

WORKDIR /app

COPY requirements.txt /tmp/requirements.txt
RUN python -c "from pathlib import Path; p = Path('/tmp/requirements.txt'); data = p.read_bytes(); encoding = 'utf-16' if data.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8'; p.write_text(data.decode(encoding), encoding='utf-8')" \
    && pip install --no-cache-dir -r /tmp/requirements.txt

COPY app.py database_manager.py ./
COPY templates ./templates
COPY static ./static
COPY instance ./instance

EXPOSE 8000

CMD ["flask", "--app", "app", "run", "--host=0.0.0.0", "--port=8000"]
