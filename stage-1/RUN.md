# Exposure Service Stage 1

## Build
```bash
docker build -t exposure-service .
```

## Run
```bash
docker run -d -p 8080:8080 -e PORT=8080 --name exposure exposure-service
```
