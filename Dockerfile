FROM node:22.21.0-bookworm-slim AS build
WORKDIR /workspace
COPY package.json package-lock.json ./
RUN npm ci --include=dev --ignore-scripts
COPY tsconfig.json ./
COPY scripts/build.mjs scripts/build.mjs
COPY app app
COPY tests tests
RUN node scripts/build.mjs

FROM node:22.21.0-bookworm-slim AS runtime
WORKDIR /workspace
ENV NODE_ENV=production
COPY package.json package-lock.json ./
RUN npm ci --omit=dev --ignore-scripts
COPY --from=build /workspace/dist/app ./dist/app
USER node
EXPOSE 8443
CMD ["node","dist/app/src/server.js"]
