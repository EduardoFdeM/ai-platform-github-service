FROM node:22-alpine AS builder

WORKDIR /app
COPY package*.json ./
RUN npm ci

ARG VITE_API_TARGET=""
ARG VITE_AUTH_SERVICE_URL=""
ARG VITE_SYNC_SERVICE_URL=""
ARG VITE_INTELLIGENCE_SERVICE_URL=""
ENV VITE_API_TARGET=$VITE_API_TARGET \
    VITE_AUTH_SERVICE_URL=$VITE_AUTH_SERVICE_URL \
    VITE_SYNC_SERVICE_URL=$VITE_SYNC_SERVICE_URL \
    VITE_INTELLIGENCE_SERVICE_URL=$VITE_INTELLIGENCE_SERVICE_URL

COPY . .
RUN npm run build

FROM nginx:1.28-alpine AS runtime
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/dist /usr/share/nginx/html
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
