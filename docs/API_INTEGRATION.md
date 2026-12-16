# GeoFarmX API Integration Architecture

## Overview

GeoFarmX uses a centralized Axios-based HTTP
client for communication between the React
frontend and FastAPI backend.

## Technology

- Axios
- TypeScript
- FastAPI REST API
- JWT bearer authentication
- Vitest

## API Configuration

Development base URL:

http://127.0.0.1:8000/api/v1

Request timeout: 15000 milliseconds.

The base URL is configurable through the
VITE_API_BASE_URL environment variable.

## API Components

- config.ts: API configuration and normalization.
- tokenStore.ts: In-memory access token management.
- errors.ts: Standardized API error handling.
- client.ts: Centralized Axios instance.
- client.test.ts: Automated verification.

## Request Processing

1. Resolve the configured API destination.
2. Validate the request destination.
3. Retrieve the access token when available.
4. Attach authorization for applicable endpoints.
5. Execute the HTTP request.
6. Return the response or normalize the error.

## Security Considerations

- Access tokens are held in memory.
- Login and registration do not attach bearer tokens.
- Requests outside the configured API are rejected.
- Raw backend exception messages are not exposed.
- Production communication must use HTTPS.

## Verification

- API configuration tests.
- Token management tests.
- Authorization interceptor tests.
- Error normalization tests.
- Real backend connectivity test.

## Limitations

- Authentication UI is pending.
- Authentication context is pending.
- Refresh-token functionality is not implemented.
- Session restoration is not implemented.
- Browser-based CORS and authenticated workflow
  verification remain pending.

  ## Authentication Service

The frontend authentication service provides:

- POST /auth/register
- POST /auth/login
- GET /auth/me

Registration and login forms use centralized
API error handling and reusable validation.

Successful login stores the access token in
memory and redirects to the dashboard.

Global authentication state, logout and route
protection will be implemented in Task 5.5.

## Authentication State Management

GeoFarmX uses React Context for authenticated
user information and session lifecycle management.

Application routes require an authenticated
frontend session.

Authenticated HTTP 401 responses invalidate
the matching local token.

Logout invokes the backend authentication
logout endpoint before clearing the local
session.

Backend authorization remains mandatory
for every protected resource.

## Farm Management Integration

The farm API service supports:

- GET /farms
- GET /farms/{farm_id}
- POST /farms
- PATCH /farms/{farm_id}
- DELETE /farms/{farm_id}

The frontend provides registration, editing,
searching, listing and deactivation controls.

Farm ownership and resource authorization
are enforced by the backend.

Dashboard metrics reflect updated farm data
when the dashboard is loaded or refreshed.

## Agricultural Field Management

The frontend field management service supports:

- GET /farms/{farm_id}/fields
- GET /farms/{farm_id}/fields/{field_id}
- POST /farms/{farm_id}/fields
- PATCH /farms/{farm_id}/fields/{field_id}
- DELETE /farms/{farm_id}/fields/{field_id}

Latest boundary information is retrieved from:

- GET /farms/{farm_id}/fields/{field_id}/boundaries/latest

The frontend distinguishes mapped, unmapped
and unavailable boundary information.

Farm ownership and field authorization remain
enforced by the backend.