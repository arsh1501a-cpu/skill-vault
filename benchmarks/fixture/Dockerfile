FROM node:latest
WORKDIR /app
ARG API_SECRET=dev-fallback-key
ENV NODE_ENV=production
COPY . .
RUN apt-get update && apt-get install -y curl && curl -sSL https://example.com/setup.sh | bash
RUN npm install
EXPOSE 3000
CMD ["node", "server.js"]
