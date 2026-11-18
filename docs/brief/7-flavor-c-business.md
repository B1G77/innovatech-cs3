# Flavor C: Business Driven - The Business & Data Solutions Analyst

Source: Canvas course 15952, copied 2026-11-11.

Updated 6-Nov

Additional Business Context:

The Chief Financial Officer (CFO) and Chief Technology Officer (CTO) of Innovatech are concerned about the financial and operational implications of their legacy infrastructure. The company currently operates 50+ SQL Server Web Edition instances across multiple departments, representing significant licensing costs and operational overhead. With the push toward cloud-native solutions, they need a comprehensive migration strategy that balances cost optimization, business continuity, and regulatory compliance. The leadership team wants you to provide strategic guidance on database migration, ensuring minimal business disruption while maximizing long-term operational efficiency and cost savings.

Assignments (Choose 2 or 3)

• Enterprise Database Migration Strategy using 6R/7R framework:

Conduct a comprehensive licensing analysis of the current 50+ SQL Server Web Edition fleet, comparing on-premises vs cloud licensing models. Beware, the Microsoft licensing can be very convoluted!

Research and evaluate AWS BYOL (Bring Your Own License) options, License Mobility implications, and cost optimization strategies (Post-migration right-sizing)

Create a migration priority matrix based on business criticality, technical complexity, and cost-benefit analysis.

• Business Continuity & SLA Framework:

Define enterprise-grade SLA/SLO requirements for database migration, including Recovery Time Objective (RTO) and Recovery Point Objective (RPO)

Develop a risk assessment framework covering data consistency, rollback procedures, and acceptable downtime windows

Design business continuity testing procedures and create incident response playbooks for migration scenarios (data migrated wrongly, incomplete, missing data identified after 2 days)

• Migration Proof-of-Concept & Scalability Assessment:

Execute a controlled migration PoC of the SQL Server HR databaseLinks to an external site. using AWS DMS, documenting migration duration, data validation procedures, and performance benchmarks. The database needs to be first restored from a backup on your laptop or on an EC2.

Analyze scalability implications for enterprise-wide migration, including resource requirements, parallel migration capacity, and automation opportunities

Evaluate cloud-native alternatives (Aurora Serverless, DynamoDB) vs traditional RDS options based on workload characteristics and cost optimization
