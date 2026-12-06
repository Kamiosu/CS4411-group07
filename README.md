# Right Engine, Right Table: MariaDB's Pluggable Storage Architecture

Group 7, COMPSCI 4411/9538 (Databases II), Western University, Fall 2026.
Terence Jiang, Sean Kenyon, William Du, Kishore Piratheepan, Stanislav Rayevskiy.

This repository holds everything needed to rerun the five experiments in our
report: the database servers (Docker), each experiment's scripts, and its results.

## Download and install the required tools

Install Docker to rerun any experiment. Install the other tools only if your experiment uses them. You can view the saved results without installing these tools.

### Docker and Docker Compose

- **Windows or macOS.** Download and install Docker Desktop for your operating system. It includes Docker Compose. [Docker Desktop installation](https://docs.docker.com/compose/install/#docker-desktop-recommended)
- **Linux.** Install Docker Engine for your distribution, then install the Compose plugin. [Docker Engine installation](https://docs.docker.com/engine/install/) · [Compose plugin installation](https://docs.docker.com/compose/install/linux/)

Start Docker Desktop or the Docker Engine service, then check the installation:

```sh
docker info
docker compose version
```

The project uses Docker images for MariaDB, MySQL, and ColumnStore. The Experiment 5 image also includes sysbench and the plotting tools. Follow the experiment README to pull or build the required images.

### Python and notebook tools

Install Python for Experiments 1, 3, and 4, or if you choose the local Python option for Experiment 2. Use the version and virtual environment instructions in the experiment README. [Download Python](https://www.python.org/downloads/)

| Experiment | Python setup |
|---|---|
| [1. Query optimization](exp1-query-optimization/README.md) | Install `pymysql`, `numpy`, and `matplotlib` using `python -m pip install pymysql numpy matplotlib`. |
| [2. Transactions and locking](exp2-transactions/README.md) | For the local option, install `requirements.txt` using `python -m pip install -r requirements.txt` from the experiment folder. The Docker option includes Python. |
| [3. Indexing and writes](exp3-indexing/README.md) | Follow the documented Python 3.14.10 setup and install the experiment's `requirements.txt`. Open `Experiment3.ipynb` in a Jupyter-capable editor and select the project's virtual environment as the kernel. [VS Code Jupyter setup](https://code.visualstudio.com/docs/datascience/jupyter-notebooks) |
| [4. Analytical processing](exp4-analytics/README.md) | Use Python 3.11 or newer and install the experiment's `requirements.txt`. The setup commands use a Bash-compatible shell. On Apple Silicon, Docker uses AMD64 emulation for the pinned ColumnStore image. |
| [5. MariaDB vs. MySQL](exp5-mariadb-vs-mysql/README.md) | The benchmark and analysis both run in Docker, so a local Python installation is optional for this experiment. |

### Quarto (optional)

Install Quarto if you want to regenerate the HTML reports for Experiments 2 or 3. After installing it, run `quarto --version` to check that it is available in your terminal. [Download Quarto](https://quarto.org/docs/download/)

## The shared servers

All servers are defined in `docker-compose.yml`, with their settings in `config/`.
Run commands from this folder. On first setup, or after changing the MariaDB
Dockerfile or its initialization SQL, build and start the shared MariaDB service.

```bash
docker compose up -d --build --wait mariadb
```

For routine starts, use the commands below.

| Server | Start it | Connect from your laptop |
|---|---|---|
| MariaDB 12.3 | `docker compose up -d --wait mariadb` | `127.0.0.1`, port 3306, user `sbtest`, password `sbtest` |
| MySQL 9.7 | `docker compose up -d --wait mysql` | `127.0.0.1`, port 3307, user `sbtest`, password `sbtest` |
| ColumnStore | to be added (Experiment 4) | |

Stop a server with `docker compose stop mariadb` (or `mysql`). Wipe every
database and start fresh with `docker compose down -v`.

When you run a benchmark, start only the server you are testing, so two servers
never compete for the same machine. If port 3306 or 3307 is already taken on
your laptop (for example by a MySQL you installed), stop that first.

### Repair an existing MariaDB volume

On first startup with a fresh volume, MariaDB creates the Experiment 3
database, account, and MyRocks flush procedure automatically. If the notebook
reports a missing database or a denied `benchmark_admin.flush_rocksdb` call,
the volume may have been initialized before this setup ran.

Build and start MariaDB using the first command above. Then open the MariaDB
client from the repo root and enter the root password for your database.

```bash
docker compose exec mariadb mariadb -uroot -p
```

At the MariaDB prompt, apply the initialization script. It restores the lab
password and procedure grant for `benchmark` and keeps the saved data.

```sql
SOURCE /docker-entrypoint-initdb.d/10-flush-rocksdb.sql
```

## The experiments

| # | Experiment | Engines | Owner | Folder |
|---|---|---|---|---|
| 1 | Query optimization | InnoDB | Terence Jiang | `exp1-query-optimization/` |
| 2 | Transactions and locking | InnoDB, Aria | Sean Kenyon | `exp2-transactions/` |
| 3 | Indexing and writes | InnoDB, Aria, MyRocks | Stanislav Rayevskiy | `exp3-indexing/` |
| 4 | Analytical processing | InnoDB, ColumnStore | Kishore Piratheepan | `exp4-analytics/` |
| 5 | MariaDB vs. MySQL | InnoDB on both | William Du | `exp5-mariadb-vs-mysql/` |

Each folder has its own README with the exact steps to rerun that experiment.

## Rules for the group

- Put your scripts, and the results the report uses, in your own experiment folder.
- Don't change `config/mariadb.cnf` or `config/mysql.cnf` without telling the
  group: Experiment 5 depends on the two files matching.
- Record the machine you ran on (CPU, RAM, disk) in your experiment's README.
