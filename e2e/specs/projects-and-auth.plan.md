# TestPilot AI - projects and authentication

## Application Overview

TestPilot AI is a web application for testing REST APIs. A signed-in user creates a project in the Workspace, then uploads a specification and sets the target environment and its authentication on the API Setup page. This plan covers project creation and the authentication form. Every scenario starts signed in on the Workspace page.

## Test Scenarios

### 1. Projects

**Seed:** `tests/ai/seed.spec.ts`

#### 1.1. Create a project

**File:** `tests/ai/create-project.spec.ts`

**Steps:**
  1. Click '+ New project'
    - expect: The 'New project' dialog opens
  2. Enter a unique name and the description 'Created by the AI agent'
  3. Click 'Create project'
    - expect: The API Setup page opens
    - expect: The breadcrumb shows the project name
  4. Click 'Workspace' in the breadcrumb
    - expect: The table shows the new project with status No specification

#### 1.2. Refuse a duplicate project name

**File:** `tests/ai/refuse-duplicate-project.spec.ts`

**Steps:**
  1. Create a project with a unique name and return to the Workspace
  2. Open the dialog again and submit the same name
    - expect: The message 'A project with this name already exists' is shown
    - expect: The dialog stays open

### 2. Target authentication

**Seed:** `tests/ai/seed.spec.ts`

#### 2.1. Save an API key

**File:** `tests/ai/save-api-key.spec.ts`

**Steps:**
  1. Create a project and upload test-data/specs/bookstore.yaml
    - expect: 'Uploaded and valid' is shown
  2. Enter the environment name 'local' and base URL http://localhost:8101
  3. Choose the type 'API key', name 'X-API-Key' and key 'demo-key-123456'
  4. Click 'Save and explore'
    - expect: The toast 'Settings saved.' is shown
    - expect: The saved key is shown masked as ****3456
    - expect: The key field is empty again

#### 2.2. Require both Basic credentials

**File:** `tests/ai/require-basic-credentials.spec.ts`

**Steps:**
  1. Create a project
  2. Choose the type 'Basic' and click 'Save and explore'
    - expect: 'Username is required' is shown
    - expect: 'Password is required' is shown
    - expect: 'Base URL is required' is shown
