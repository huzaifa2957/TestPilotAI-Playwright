# Playwright MCP session

Claude drives the running application through the `@playwright/mcp` server.

## 1. `browser_navigate`

**Input:** `{"url": "http://localhost:5183/signin"}`

````
### Ran Playwright code
```js
await page.goto('http://localhost:5183/signin');
```
### Page
- Page URL: http://localhost:5183/signin
- Page Title: TestPilot AI
### Snapshot r1
````

## 2. `browser_type`

**Input:** `{"element": "Email", "target": "#f-email", "text": "codegen@example.com"}`

````
### Ran Playwright code
```js
await page.locator('#f-email').fill('codegen@example.com');
```
````

## 3. `browser_type`

**Input:** `{"element": "Password", "target": "#f-password", "text": "Passw0rd-e2e", "submit": true}`

````
### Ran Playwright code
```js
await page.locator('#f-password').fill('Passw0rd-e2e');
await page.locator('#f-password').press('Enter');
```
### Page
- Page URL: http://localhost:5183/workspace
- Page Title: TestPilot AI
### Snapshot r2
````

## 4. `browser_wait_for`

**Input:** `{"text": "Recorded project"}`

````
### Result
Waited for Recorded project
### Ran Playwright code
```js
await page.getByText("Recorded project").first().waitFor({ state: 'visible' });
```
### Page
- Page URL: http://localhost:5183/workspace
- Page Title: TestPilot AI
### Snapshot r2
### Snapshot changes since r2
- None
````

## 5. `browser_find`

**Input:** `{"text": "Recorded project"}`

````
### Result
Found 1 match for "Recorded project":

- generic [ref=e43]:
  - main [ref=e68]:
    - generic [ref=e69]:
      - table [ref=e78]:
        - rowgroup [ref=e79]:
          - row [ref=e80]:
            ...
            - columnheader "Status" [ref=e84]
        - rowgroup [ref=e85]:
          - row [ref=e86] [cursor=pointer]:
            - cell "Recorded project" [ref=e87]
            - cell "—" [ref=e88]
            - cell "0/0" [ref=e89]
            - cell "No specification" [ref=e90]
````

## 6. `browser_network_requests`

**Input:** `{"static": false}`

````
### Result
9. [POST] http://localhost:8100/api/auth/login => [200] OK
10. [GET] http://localhost:8100/api/projects => [200] OK
11. [GET] http://localhost:8100/api/auth/me => [200] OK

Note: 9 static requests not shown, run with "static" option to see them.
````

## 7. `browser_take_screenshot`

**Input:** `{"filename": "mcp-workspace.png", "type": "png"}`

````
### Result
- [Screenshot of viewport](./mcp-workspace.png)
### Ran Playwright code
```js
// Screenshot viewport and save it as ./mcp-workspace.png
await page.screenshot({
  path: './mcp-workspace.png',
  scale: 'css',
  type: 'png'
});
```
````
