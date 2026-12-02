from typing import Annotated

from fastapi import Body, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StrictBool, StringConstraints
from typing_extensions import TypedDict

from src.routes.prioritize import router as priority_router

app = FastAPI(
    title="Task API",
    version="1.0",
    description="Create, read, update, and delete tasks stored in memory.",
    responses={"4XX": {"description": "Request error with a JSON error message"}},
)


tasks = [
    {"id": 1, "title": "Read the API assignment", "done": True},
    {"id": 2, "title": "Practice curl commands", "done": False},
    {"id": 3, "title": "Try Swagger UI", "done": False},
]


next_task_id = len(tasks) + 1
Title = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1)]


class TaskCreate(BaseModel):
    title: Title


class TaskUpdate(TypedDict, total=False):
    __pydantic_config__ = ConfigDict(extra="forbid")

    title: Title
    done: StrictBool


app.include_router(priority_router)


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    error = exc.errors()[0]
    location = ".".join(str(part) for part in error["loc"])
    return JSONResponse(status_code=400, content={"error": f"{location}: {error['msg']}"})


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})


def find_task(task_id: int):
    for task in tasks:
        if task["id"] == task_id:
            return task
    raise HTTPException(status_code=404, detail=f"Task {task_id} not found")


@app.get("/", description="Show the API name, version, and task collection.")
async def root():
    return {"name": "Task API", "version": "1.0", "endpoints": ["/tasks", "/prioritize"]}


@app.get("/health", description="Check that the server is running.")
async def health():
    return {"status": "ok"}


@app.get("/tasks", description="List all tasks currently in memory.")
async def list_tasks():
    return tasks


@app.get("/tasks/{id}", description="Get a task by its numeric ID.")
async def get_task(id: int):
    return find_task(id)


@app.post("/tasks", status_code=201, description="Create a task with a title and mark it as open.")
async def create_task(body: TaskCreate):
    global next_task_id
    task = {"id": next_task_id, "title": body.title, "done": False}
    next_task_id += 1
    tasks.append(task)
    return task


@app.put("/tasks/{id}", description="Change the title, completion status, or both.")
async def update_task(id: int, body: Annotated[TaskUpdate, Body(min_length=1)]):
    task = find_task(id)
    task.update(body)
    return task


@app.delete("/tasks/{id}", status_code=204, description="Delete a task by its numeric ID.")
async def delete_task(id: int):
    tasks.remove(find_task(id))
    return Response(status_code=204)
