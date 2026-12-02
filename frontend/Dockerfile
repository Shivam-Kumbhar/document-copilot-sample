FROM node:22.14.0-alpine AS builder

WORKDIR /app

COPY package.json pnpm-lock.yaml .npmrc ./
RUN npm install --global pnpm@12.23.0 \
    && pnpm install --frozen-lockfile

ARG VITE_API_BASE_URL
ARG VITE_SUPABASE_URL
ARG VITE_SUPABASE_ANON_KEY
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL \
    VITE_SUPABASE_URL=$VITE_SUPABASE_URL \
    VITE_SUPABASE_ANON_KEY=$VITE_SUPABASE_ANON_KEY

COPY index.html ./
COPY public ./public
COPY src ./src
COPY tsconfig*.json vite.config.ts eslint.config.js ./
RUN test -n "$VITE_API_BASE_URL" \
    && test -n "$VITE_SUPABASE_URL" \
    && test -n "$VITE_SUPABASE_ANON_KEY" \
    && pnpm build

FROM nginx:1.27.4-alpine

COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY --from=builder /app/dist /usr/share/nginx/html

EXPOSE 8080
