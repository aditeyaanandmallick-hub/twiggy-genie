
# Twiggy Genie
### Order Food from Any AI Assistant, Over MCP

Twiggy Genie is an AI-powered food ordering platform that connects restaurant discovery, personalized food recommendations, cart management, and order processing through the Model Context Protocol (MCP).

It provides a unified interface where users can explore restaurants, discover menus, manage carts, and interact with an AI assistant to simplify the food ordering experience.

## Key Features

- **User Authentication:** Account registration and secure login.
- **Restaurant Discovery:** Explore available restaurants and food options.
- **Menu Exploration:** Browse restaurant menus and discover dishes.
- **Personalized Recommendations:** Consider dietary preferences, allergens, and budget.
- **Smart Cart Management:** Add items, review selections, and manage orders.
- **Order Processing:** Preview and place food orders.
- **Order Tracking:** Access order status and order history.
- **AI Assistant:** Interact through a conversational food-ordering interface.
- **MCP Integration:** Expose food-ordering capabilities through MCP tools for compatible AI clients.

## MCP Capabilities

Twiggy Genie provides the following MCP tools:

| Tool | Description |
|---|---|
| `search_restaurants` | Discover restaurants |
| `get_menu` | Retrieve restaurant menus |
| `add_to_cart` | Add dishes to the cart |
| `view_cart` | Review cart contents |
| `preview_order` | Preview an order |
| `place_order` | Place an order |
| `track_order` | Track an existing order |
| `cancel_order` | Cancel an order |

## Technology Stack

**Backend**
- Python
- FastAPI
- SQLAlchemy
- JSON Web Tokens (JWT)

**Frontend**
- HTML5
- CSS3
- JavaScript

**AI and Interoperability**
- Model Context Protocol (MCP)
- Conversational food-ordering assistant

**Database**
- SQLite for local development
- PostgreSQL-compatible configuration for hosted deployments

## Project Structure

```text
TWIGGY-GENIE/
│
├── backend/
│   ├── agent/
│   ├── api/
│   ├── core/
│   ├── database/
│   └── mcp_server/
│
├── frontend/
│   ├── index.html
│   ├── style.css
│   └── app.js
│
├── dataset/
├── tests/
├── docs/
├── requirements.txt
├── pyproject.toml
└── README.md
```

## Local Installation

### 1. Clone the repository

```bash
git clone https://github.com/aditeyaanandmallick-hub/twiggy-genie.git
cd twiggy-genie
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

### 3. Activate the environment

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

### 4. Install dependencies

```bash
python -m pip install -r requirements.txt
```

### 5. Start the backend

```bash
python -m uvicorn backend.main:app --reload
```

Backend API:

```text
http://127.0.0.1:8000
```

API documentation:

```text
http://127.0.0.1:8000/docs
```

### 6. Start the frontend

Open another terminal:

```bash
cd frontend
python -m http.server 5500
```

Open the application:

```text
http://127.0.0.1:5500
```

## Environment Configuration

Configure deployment-specific environment variables before hosting:

- `DATABASE_URL` — Persistent database connection string.
- `JWT_SECRET` — Secure secret used for token signing.

Never commit production credentials, database passwords, or private environment files to version control.

## Deployment

Twiggy Genie is structured for deployment with a hosted frontend and FastAPI backend. Production deployment requires persistent database storage and correctly configured environment variables.

## Project Vision

Twiggy Genie aims to make food ordering accessible through conversational AI by connecting everyday food discovery and ordering workflows with interoperable AI assistants through MCP.

## License

All rights reserved. Contact the project maintainers for permission to reuse or distribute this project.
```

**Save and push it to GitHub:**

```powershell
cd C:\Users\Admin\TWIGGY-GENIE
git add README.md
git commit -m "Add project documentation"
git push
```

This gives your GitHub repository a polished project overview, installation guide, feature list, and MCP tool documentation.