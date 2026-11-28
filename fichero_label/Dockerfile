FROM python:3.12-alpine

RUN apk add --no-cache font-dejavu

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY app /app
WORKDIR /app
CMD ["python3", "-u", "main.py"]
