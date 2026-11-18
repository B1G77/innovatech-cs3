# Flavor B: Developer Driven - The Automation & DevOps Specialist

Source: Canvas course 15952, copied 2026-11-11.

Assignments (Choose 2 or 3)

Application Development & Containerization::

Develop a basic 3-tier self-service portal (e.g., for password resets or viewing assigned resources). This includes a simple frontend, a backend API, and a database (RDBMS or NoSQL).

Containerize the frontend and backend components of the portal.

REQ-NCA-FlavorB-01: The system must provide a web-based self-service portal enabling employees to perform predefined IT actions (e.g., password reset, software requests) without direct IT intervention.

REQ-NCA-FlavorB-02: The self-service portal must be designed as a 3-tier application (frontend and backend API with a database).

REQ-NCA-FlavorB-03: The system must utilize APIs for communication between the self-service portal components and backend services (e.g., identity systems, ticketing systems).

REQ-NCA-FlavorB-04: The system must provide persistent storage.

REQ-NCA-FlavorB-05: Applications deployed on Kubernetes must be designed and configured for high availability and resilience (design for failure).

Automated Application Testing:

Design and implement a comprehensive suite of automated tests for the self-service application's API.

This must include unit tests for individual functions/methods and integration tests that verify interactions between different components (e.g., API and database).

Integrate this test suite directly into the main CI/CD pipeline. The pipeline must be configured to fail the build if the tests do not pass, preventing faulty code from being deployed.

Orchestration with Docker Swarm:

As a research and comparison task, deploy the same orchestration application onto a Docker Swarm

You must use IaC to provision the servers for the Swarm cluster.

Create the necessary Docker stack files (similar to Docker Compose) to run the application on Swarm.

This deployment should run in parallel to the primary orchestrator chosen for the core assignment (e.g., a managed Kubernetes service).

Comparative Analysis and Advisory:

In your final advisory report, write a detailed comparison between your primary orchestrator and Docker Swarm for this specific use case.

Analyze them based on criteria such as ease of setup, management overhead, scalability features, security model, and cost.

Provide a recommendation to Innovatech on which orchestrator to use for different types of future projects.
