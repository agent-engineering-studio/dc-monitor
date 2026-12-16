# Proxy inverso con certificato automatico (issue #13). Caddy gira come utente senza privilegi: dentro il
# contenitore ascolta su 8080 e 8443, Compose li pubblica su 80 e 443 dell'host.
FROM caddy:2.10.2-alpine
RUN addgroup -S -g 1000 caddyu && adduser -S -u 1000 -G caddyu caddyu \
 && mkdir -p /data /config && chown -R caddyu:caddyu /data /config
COPY Caddyfile /etc/caddy/Caddyfile
USER caddyu
