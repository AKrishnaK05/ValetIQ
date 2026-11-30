FROM node:20-alpine AS build

WORKDIR /app
COPY frontend/admin_dashboard/package.json frontend/admin_dashboard/package-lock.json ./
RUN npm ci
COPY frontend/admin_dashboard/index.html frontend/admin_dashboard/tsconfig.json frontend/admin_dashboard/vite.config.ts ./
COPY frontend/admin_dashboard/src ./src
RUN npm run build

FROM nginx:1.27-alpine
COPY infrastructure/docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
