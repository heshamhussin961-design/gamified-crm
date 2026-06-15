FROM node:20-alpine

WORKDIR /app

RUN apk add --no-cache git

# install deps first (better layer caching)
COPY package.json ./
RUN npm install --omit=dev

COPY server.js ./

# persistent WhatsApp session credentials live here (mount a volume)
ENV WA_SESSIONS_DIR=/app/sessions
RUN mkdir -p /app/sessions

EXPOSE 8088

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD wget -qO- http://localhost:8088/health || exit 1

CMD ["node", "server.js"]
