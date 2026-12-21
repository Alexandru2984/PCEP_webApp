FROM postgres:16-alpine@sha256:38fc304aa5b136f221507ef048367b45c83eb46f171b72bb944de128966a79d6

# The restore drill may use this locally reviewed image only when Docker no
# longer retains metadata for the exact image of the still-running container.
LABEL com.pcep.restore-profile="pcep-postgres-16-v1" \
      org.opencontainers.image.base.name="postgres:16-alpine@sha256:38fc304aa5b136f221507ef048367b45c83eb46f171b72bb944de128966a79d6"

# The versioned upstream image can lag Alpine security updates between rebuilds.
# Compose starts the image as postgres, so the root-only user switcher is unused.
# Removing it reduces attack surface and excludes its independently compiled Go
# runtime from the production image.
RUN apk upgrade --no-cache \
    && rm /usr/local/bin/gosu

COPY init-app-role.sh /docker-entrypoint-initdb.d/10-pcep-app-role.sh

USER postgres
