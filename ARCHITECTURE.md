# Twiggy Genie — System Architecture

## 1. Overview

Twiggy Genie is an AI-powered food ordering platform designed to connect restaurant discovery and food-ordering workflows with compatible AI assistants through the Model Context Protocol (MCP).

The system combines a web-based user interface, a FastAPI backend, database services, and MCP-powered tools.

## 2. High-Level Architecture

```text
                 USER
                   |
                   v
          FRONTEND APPLICATION
          HTML / CSS / JavaScript
                   |
                   v
             FASTAPI BACKEND
                   |
        +----------+----------+
        |          |          |
        v          v          v
   AUTHENTICATION REST API   AI AGENT
        |          |          |
        +----------+----------+
                   |
                   v
              DATABASE
                   |
                   v
             MCP SERVER
                   |
                   v
          COMPATIBLE AI CLIENTS
```

## 3. Technology Architecture

### Frontend Layer

The frontend provides the main user interaction experience.

Technologies:
- HTML5
- CSS3
- JavaScript

Responsibilities:
- User registration and login
- Restaurant discovery
- Menu browsing
- Cart management
- Order interactions
- Conversational assistant interface
- Communication with backend APIs

### Backend Layer

The backend is implemented using FastAPI and Python.

Responsibilities:
- API request handling
- Authentication and authorization
- Restaurant and menu operations
- Cart management
- Order processing
- Order tracking
- AI assistant integration
- MCP server integration

### Authentication Layer

JWT-based authentication protects user-specific operations.

Authentication workflow:

1. User submits login credentials.
2. Backend validates the credentials.
3. Backend issues an access token.
4. Frontend stores the token for the session.
5. Protected API requests include the bearer token.
6. Backend validates the token before allowing access.

### Database Layer

SQLAlchemy provides database interaction and ORM functionality.

The database stores application information such as:
- User accounts
- Restaurant information
- Menu items
- Cart data
- Orders
- Order status

SQLite is configured for local development. Production deployments should use persistent hosted database storage.

## 4. MCP Architecture

Twiggy Genie uses the Model Context Protocol to expose food-ordering functionality to compatible AI clients.

The MCP server exposes these tools:

| MCP Tool | Responsibility |
|---|---|
| search_restaurants | Search available restaurants |
| get_menu | Retrieve restaurant menus |
| add_to_cart | Add selected food items |
| view_cart | Retrieve cart contents |
| preview_order | Preview order details |
| place_order | Submit an order |
| track_order | Retrieve order status |
| cancel_order | Request order cancellation |

### MCP Request Flow

1. An MCP-compatible client connects to the Twiggy Genie MCP endpoint.
2. The client discovers available tools.
3. The client invokes a tool with structured arguments.
4. The MCP server validates the request and authentication.
5. The relevant application operation is executed.
6. A structured response is returned to the client.

## 5. API Architecture

The FastAPI application organizes functionality into separate route modules.

| Module | Responsibility |
|---|---|
| auth_routes.py | Registration and authentication |
| routes.py | Restaurant and menu operations |
| order_routes.py | Order operations |
| agent_routes.py | Conversational assistant API |

The application also exposes health and service information endpoints.

## 6. Security Design

Security measures include:

- JWT-based authentication
- Protected user-specific operations
- Bearer-token validation
- Password verification
- Environment-based production secrets
- Server-side order validation
- Database-backed application records

Production deployments must use HTTPS, a persistent database, and securely configured environment variables.

## 7. Deployment Architecture

The intended deployment architecture uses Vercel for application hosting.

Production configuration should provide:

- Frontend static asset hosting
- FastAPI serverless function support
- Correct API and MCP routing
- Persistent external database connectivity
- Secure environment variables

Local SQLite storage is intended for development and should not be treated as persistent production storage.

## 8. Project Directory Structure

```text
TWIGGY-GENIE/
|
|-- backend/
|   |-- agent/
|   |-- api/
|   |-- core/
|   |-- database/
|   |-- mcp_server/
|   |-- main.py
|
|-- frontend/
|   |-- index.html
|   |-- style.css
|   |-- app.js
|
|-- dataset/
|-- docs/
|-- tests/
|-- requirements.txt
|-- pyproject.toml
|-- README.md
|-- ARCHITECTURE.md
```

## 9. Design Principles

- Modular backend architecture
- Separation of frontend and backend responsibilities
- Reusable API operations
- Standardized AI interoperability through MCP
- Secure authentication
- Structured order-processing workflows
- Extensible integration with compatible AI clients

## 10. Future Scope

Potential extensions include:

- Integration with additional restaurant providers
- More advanced AI-driven recommendations
- Real-time order status updates
- Additional MCP-compatible AI clients
- Scalable hosted database infrastructure
- Analytics and personalization improvements

---

Twiggy Genie — Order Food from Any AI Assistant, Over MCP.
