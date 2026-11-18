# Flavor A: Tech Driven - The Infrastructure Performance Engineer

Source: Canvas course 15952, copied 2026-11-11.

Additional Business Context:

Ensure the new automated infrastructure is not just functional, but also robust, performant, and ready to handle growth without failure.

Assignments (Choose 2-3)

Automated Performance and Load Testing:

Design and implement an automated testing suite specifically for infrastructure performance. This is separate from the application's functional testing.

Use load testing tools (e.g., K6, JMeter, Locust) to simulate high numbers of concurrent users accessing the self-service portal.

Execute stress tests to identify the breaking points of the application's infrastructure (API, database, container host).

Integrate these performance tests into a dedicated pipeline that can be run on-demand against the testing or acceptance environment.

Based on your performance test results, analyze bottlenecks in the system. Is it the database, the API compute resources, or network throughput?

Advisory on Performance & Reliability:

In your final report, include a dedicated chapter on performance, reliability, and scalability.

Provide concrete, evidence-based recommendations for infrastructure optimization (e.g., "Increase database tier from X to Y", "Implement a CDN for static assets", "Set auto-scaling threshold to 80% CPU").

Orchestration with Docker Swarm:

As a research and comparison task, deploy the same orchestration application onto a Docker Swarm

You must use IaC to provision the servers for the Swarm cluster.

Create the necessary Docker stack files (similar to Docker Compose) to run the application on Swarm.

This deployment should run in parallel to the primary orchestrator chosen for the core assignment (e.g., a managed Kubernetes service).

Comparative Analysis and Advisory:

In your final advisory report, write a detailed comparison between your primary orchestrator and Docker Swarm for this specific use case.

Analyze them based on criteria such as ease of setup, management overhead, scalability features, security model, and cost.

Provide a recommendation to Innovatech on which orchestrator to use for different types of future projects.
