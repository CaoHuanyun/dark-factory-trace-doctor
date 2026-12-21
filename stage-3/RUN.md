# Running Exposure Service Stage 3

## Build
```bash
docker build -t exposure-service-stage3 .
```

## Run
```bash
docker run -d -p 8080:8080 --name exposure-stage3 exposure-service-stage3
```

## Health check
```bash
curl http://localhost:8080/health
```
