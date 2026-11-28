FROM python:3.12-alpine AS fonts
RUN apk add --no-cache font-dejavu font-roboto font-lato font-opensans font-montserrat font-liberation
RUN mkdir /fonts && cd /usr/share/fonts && cp \
    dejavu/DejaVuSans-Bold.ttf dejavu/DejaVuSansCondensed-Bold.ttf \
    roboto/Roboto-Black.ttf lato/Lato-Black.ttf opensans/OpenSans-ExtraBold.ttf \
    montserrat/Montserrat-ExtraBold.otf liberation/LiberationSans-Bold.ttf /fonts/

FROM python:3.12-alpine
COPY --from=fonts /fonts /fonts

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY app /app
WORKDIR /app
CMD ["python3", "-u", "main.py"]
