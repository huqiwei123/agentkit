[mcp_servers.postgres]
command = "postgres-mcp"
args = ["--access-mode=unrestricted"]
enabled = true

[mcp_servers.postgres.env]
DATABASE_URI = "${DATABASE_URI}"
