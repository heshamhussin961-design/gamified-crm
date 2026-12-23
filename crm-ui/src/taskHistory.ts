export type TaskSummary={
  id:string;
  instruction:string;
  status:string;
  waiting_steps?:number;
  steps?:{status:string}[];
};

export function groupTasks(all:TaskSummary[]){
  const review=all.filter(job=>job.status==='blocked'||job.status==='needs_review');
  return {
    all,review,
    blocked:review.filter(job=>job.status==='blocked'),
    needs_review:review.filter(job=>job.status==='needs_review'),
  };
}

export function waitingCount(job:Pick<TaskSummary,'waiting_steps'|'steps'>){
  return job.waiting_steps ?? job.steps?.filter(step=>step.status==='waiting').length ?? 0;
}
