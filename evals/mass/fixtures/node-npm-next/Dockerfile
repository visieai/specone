FROM node:26.13.1-alpine AS build
WORKDIR /app
COPY . .
RUN npm ci && npm run build

FROM node:26.13.1-alpine
WORKDIR /app
COPY --from=build /app/.next ./.next
CMD ["npx", "next", "start"]
