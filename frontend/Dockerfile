FROM node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY . .
RUN npm run build

# Unprivileged nginx: runs as a non-root user and listens on 8080.
FROM nginxinc/nginx-unprivileged:stable-alpine
# Lets a host's image clean-up spare Flex versions kept for a rollback (scripts/deploy.ps1
# keeps the last three).
LABEL flex.rollback="keep"
COPY templates/default.conf.template /etc/nginx/templates/default.conf.template
COPY security-headers.conf /etc/nginx/snippets/security-headers.conf
COPY --from=build /app/dist /usr/share/nginx/html
# Only FLEX_* variables are substituted, so nginx's own $variables stay intact.
ENV FLEX_API_HOST=backend \
    FLEX_TRUSTED_PROXY=127.0.0.1/32 \
    NGINX_ENVSUBST_FILTER=^FLEX_
EXPOSE 8080
