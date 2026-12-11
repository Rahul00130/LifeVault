FROM golang:1.25-alpine AS build
RUN CGO_ENABLED=0 go install github.com/minio/minio@RELEASE.2025-10-15T17-29-55Z

FROM alpine:3.23
RUN addgroup -g 10001 minio && adduser -D -H -u 10001 -G minio minio && mkdir /data && chown minio:minio /data
COPY --from=build /go/bin/minio /usr/local/bin/minio
USER 10001
EXPOSE 9000
ENTRYPOINT ["minio"]
