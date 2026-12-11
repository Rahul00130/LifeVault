import { spawn } from "node:child_process"
import { fileURLToPath } from "node:url"

const python =
  process.platform === "win32"
    ? "../../.venv/Scripts/python.exe"
    : "../../.venv/bin/python"
const child = spawn(
  fileURLToPath(new URL(python, import.meta.url)),
  [
    "-m",
    "uvicorn",
    "app.main:app",
    "--host",
    "127.0.0.1",
    "--port",
    "8000",
    "--no-access-log",
    "--no-server-header",
  ],
  {
    cwd: fileURLToPath(new URL("../../backend", import.meta.url)),
    stdio: "inherit",
  },
)
child.on("error", (error) => {
  console.error(error.message)
  process.exitCode = 1
})
child.on("exit", (code) => {
  process.exitCode = code ?? 1
})
for (const signal of ["SIGINT", "SIGTERM"])
  process.on(signal, () => child.kill(signal))
