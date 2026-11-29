# CLAUDE.md: CodePipeline + Elastic Beanstalk reference runbook

This file is a reusable runbook for the CI/CD exercise in this repo. Use it as the starting point when you rebuild this pipeline for a real GenAI app. It records what worked, the mistakes to avoid, and the cleanup order.

## What this builds

```
GitHub (main branch)
  -> CodePipeline (pipeline-demo)
     -> Source:  CodeConnections (GitHub App) -> CODE_ZIP artifact
     -> Build:   CodeBuild (buildspec.yml)     -> build artifact
     -> Deploy:  Elastic Beanstalk (Python 3.12, Amazon Linux 2023, single instance)
  -> Streamlit app served on port 8000 via Procfile
```

Region: `us-east-1`. Use a named AWS CLI profile, never the `default` profile, for this work.

## Naming used in this exercise

| Resource | Name |
|---|---|
| GitHub repo | `aws-pipeline-demo` |
| EB application | `pipeline demo app` (spaces are allowed here) |
| EB environment | `pipeline-demoenv` (EB rejects spaces in environment names) |
| CodeConnections | `github-connection` (later replaced by `github-connection-2`) |
| CodeBuild project | `pipeline-demo-build` |
| CodePipeline | `pipeline-demo` |

Reuse the same pattern for your GenAI app, for example `genai-chat-app`, `genai-chat-env`.

## Prerequisites

1. **AWS CLI profile works.** Verify with `aws sts get-caller-identity --profile <profile>`. If it fails with `InvalidClientTokenId` or `ExpiredToken`, fix the credentials first.
2. **uv installed** for Python project management. Pin Python to 3.12 to match the EB platform.
3. **Model access enabled** in Bedrock (us-east-1) for any model your GenAI app calls. Access is per model and must be granted in the console first.

## Phase checklist

### Phase 1: local project and GitHub

```bash
uv init <app-name> --app --python 3.12 --vcs git
cd <app-name>
uv add streamlit          # and your GenAI SDK, e.g. boto3
rm main.py
git branch --show-current # should be main
```

Required files in the project root:

- `app.py`: the Streamlit app
- `Procfile`: `web: streamlit run app.py --server.port 8000 --server.address 0.0.0.0 --server.headless true`
- `requirements.txt`: generated, not hand-written: `uv export --no-hashes --no-emit-project -o requirements.txt`
- `buildspec.yml`: CodeBuild steps
- `.streamlit/config.toml`: `[theme] base = "light"` (stops dark-mode text on light backgrounds)
- `.gitignore`: at least `.venv/`, `__pycache__/`, `.DS_Store`, `.env`

Check first that the folder really is its own repo. Run `git init -b main` if needed. Watch for a parent home-folder repo picking up your commands. Check `git remote -v` before any push.

```bash
git remote add origin https://github.com/<github-user>/<repo>.git
git push -u origin main
```

### Phase 2: Elastic Beanstalk

1. **IAM first** (IAM console → Roles):
   - EC2 role `aws-elasticbeanstalk-ec2-role` with `AWSElasticBeanstalkWebTier`, `AWSElasticBeanstalkWorkerTier`, `AWSElasticBeanstalkMulticontainerDocker`. Creating it in the console also creates the instance profile of the same name.
   - Service role `aws-elasticbeanstalk-service-role` with `AWSElasticBeanstalkEnhancedHealth` and `AWSElasticBeanstalkManagedUpdatesCustomerRolePolicy`.
2. **Create application** from the EB console. This page has no platform choice. Only the name is asked.
3. **Create environment** from the application page: Web server environment → Managed platform, Python, Python 3.12 on Amazon Linux 2023 → Sample application → Single instance preset → existing service role and instance profile.
4. Creation takes 5 to 10 minutes. Confirm the health is Green and the sample page loads.

Verify with the CLI:

```bash
aws elasticbeanstalk describe-environments --region us-east-1 --environment-names <env> --query 'Environments[].{Health:Health,Status:Status}'
```

### Phase 3: CodePipeline

1. **GitHub connection:** search for **CodeConnections** in the console (the old Developer Tools menu isn't always visible). Create the connection, then click **Install a new app** and select only the repo. Without the app installed on the repo, pushes will not trigger the pipeline. This was the main trap in this exercise.
2. **CodeBuild project:** create it *before* the pipeline. Use **GitHub** as the source, not **No source**, because "No source" only allows inline build commands. Set the buildspec to `buildspec.yml`. A webhook error on the project can be ignored, because CodePipeline handles triggers.
3. **Pipeline:** Build custom pipeline → GitHub (via GitHub App) → connection, repo, `main`, start on source change → CodeBuild project chosen from the list → Elastic Beanstalk app and env.
4. **Service role permissions:** the wizard's pipeline role usually lacks Elastic Beanstalk permissions. Add `AdministratorAccess-AWSElasticBeanstalk` to `AWSCodePipelineServiceRole-<region>-<pipeline>`. This is broad, so tighten it later (see Phase 7).

If a pipeline shows `ResourceNotFoundException` on the build stage, the CodeBuild project was never created. Check with `aws codebuild list-projects`.

### Phase 4: test the trigger

1. Change a visible value (for example, a background colour) in `app.py`.
2. `git add`, `git commit`, `git push`.
3. A new execution should appear within about a minute. Confirm with:

```bash
aws codepipeline list-pipeline-executions --pipeline-name pipeline-demo --region us-east-1 --max-items 2
```

The trigger type should be `WebhookV2`. If you see `StartPipelineExecution` only, it was a manual release, so the push trigger is broken.

Check the saved connection too. `aws codepipeline get-pipeline` must show the expected connection ARN, not an old one. Saving in the console doesn't always apply, so verify it.

### Phase 5: logs

- CodeBuild: **Build history → build ID → Build logs**. Phases are DOWNLOAD_SOURCE, INSTALL, PRE_BUILD, BUILD, POST_BUILD, UPLOAD_ARTIFACTS.
- CloudWatch: the log group is `/aws/codebuild/<project>`. Filter events to find errors.
- Elastic Beanstalk: **Environment → Logs → Request logs → Last 100 lines**, and the **Events** tab.

### Phase 6: staging to prod with manual approval (not done yet)

Add a second environment (for example `genai-prod-env`) and a stage between staging and prod with a **Manual approval** action. Approvers can use an SNS topic for notifications. Use this as a separate exercise.

### Phase 7: cleanup (in this order)

1. Delete the pipeline.
2. Delete the CodeBuild project.
3. Terminate the EB environment, then delete the EB application. Termination takes about 5 to 10 minutes and stops the EC2 billing.
4. Delete the CodeConnections connections, and uninstall the **AWS Connector for GitHub** app from GitHub under **Settings → Applications → Installed GitHub Apps**.
5. Delete the IAM roles, and the instance profile `aws-elasticbeanstalk-ec2-role`.
6. Empty, then delete, the S3 buckets: the `codepipeline-<region>-...` artifact bucket and the `elasticbeanstalk-<region>-<account>` bucket.
7. Delete the CodeBuild log group `/aws/codebuild/<project>`.
8. Verify nothing is left with the CLI commands from Phase 1 to 3.

Stopping steps 1 to 3 avoids most of the cost. Steps 4 to 8 are tidy-up, but they still matter for a clean account.

## Pitfalls we hit (and how to avoid them)

| Symptom | Cause | Fix |
|---|---|---|
| Can't find "Create application" platform option | Platform is chosen in the environment wizard, not on the application page | Use Create new environment |
| Environment name rejected | Spaces are not allowed in environment names | Use hyphens |
| Browser shows light text on light background | Streamlit dark theme | `.streamlit/config.toml` with `base = "light"` |
| `Project cannot be found` in pipeline | CodeBuild project never saved (the wizard "Create project" link opened a separate tab) | Create the project first, then choose it |
| "No source" blocks buildspec file | CodeBuild requires inline commands when there is no source | Use GitHub as the project source |
| Webhook creation failed on CodeBuild | GitHub webhook can't be created by CodeBuild | Ignore it; CodePipeline handles triggers |
| Deploy fails with missing `elasticbeanstalk:CreateApplicationVersion` | Pipeline service role lacks EB permissions | Attach an EB policy to the pipeline role |
| Push doesn't start the pipeline | GitHub App not installed on the repo | Reinstall the app on the repo and recreate the connection |
| Connection shows Available but saved pipeline still uses the old one | Console edit didn't save | Verify with `get-pipeline` |
| "Retry" button not visible on the failed stage | Retry only appears for some failures | Use **Release change** |

## Adapting this to a GenAI app

- **Model access:** enable the model in the Bedrock console first. A common failure is `AccessDeniedException` even with correct IAM.
- **IAM for the app:** add Bedrock permissions to the EC2 instance role (`aws-elasticbeanstalk-ec2-role`), not to your personal user. Scope them to the specific model ARNs, for example `bedrock:InvokeModel` on `arn:aws:bedrock:us-east-1::foundation-model/<model-id>`.
- **Secrets:** never commit API keys or account IDs. Use IAM roles where possible. For secrets, use AWS Secrets Manager or EB environment properties. Set EB environment properties in the console under **Configuration → Updates, monitoring, and logging → Environment properties**.
- **Dependencies:** keep `requirements.txt` generated from uv. Make sure the boto3 version supports the Bedrock API you call.
- **Build checks:** extend `buildspec.yml` with a test step (for example `pytest`) before the deploy stage, so broken prompts or code fail the build.
- **Timeouts:** LLM calls can be slow. Set Streamlit and EB timeouts appropriately, and show a spinner in the UI.
- **Cost:** Bedrock charges per token. Use the smallest model that works for the demo, and delete the environment after testing.
- **Least privilege:** replace `AdministratorAccess-AWSElasticBeanstalk` on the pipeline role with only the EB actions the pipeline uses. Look at the CloudTrail events from a successful deploy to see which actions are needed.

## Exam topics covered

- CodePipeline stages, actions, and artifacts
- CodeBuild `buildspec.yml` phases and logs
- CodeConnections (GitHub App) and the difference between a connection and a webhook
- Elastic Beanstalk environments, platforms, and single vs load-balanced deployment
- IAM: service roles vs instance profiles vs user roles
- CloudWatch Logs for build and deploy troubleshooting
- Cleanup and cost control
