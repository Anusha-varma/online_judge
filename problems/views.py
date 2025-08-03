from django.shortcuts import render, get_object_or_404, redirect
from .models import Problem, Contest, CodeSubmission
from django.db.models import Q
from .forms import CodeSubmissionForm, ProblemForm, ContestForm
import os
import uuid
import subprocess
from pathlib import Path
from django.conf import settings
from django.contrib.auth.decorators import login_required, user_passes_test
from dotenv import load_dotenv
from django.utils import timezone
from django.contrib import messages
from django.utils.timezone import localtime
from testcase.models import TestCase
load_dotenv()

def is_admin(user):
    return user.is_superuser or user.is_staff

def problems_list(request):
    query = request.GET.get("q")
    difficulty = request.GET.get("difficulty")
    company = request.GET.get("company")

    user_profile = request.user.profile
    level = user_profile.level
    now = timezone.now()

    problems = Problem.objects.filter(level=level)

    if difficulty:
        problems = problems.filter(difficulty__iexact=difficulty)
    if query:
        problems = problems.filter(Q(title__icontains=query) | Q(description__icontains=query))
    if company:
        problems = problems.filter(company__iexact=company)

    return render(request, 'ProblemsList.html', {
        'problems': problems,
        "user_level": level,
        'selected': difficulty,
        'query': query or '',
        'now': now,
        'is_authenticated': request.user.is_authenticated,
    })

@login_required
def problem_details(request, id):
    problem = get_object_or_404(Problem, id=id)
    input_data=None
    latest_code = ""
    output = None
    expected_output = None
    verdict = None
    show_result = False
    submit_result=False
    testcase_results = []
    language = request.GET.get('language', 'py')
    latest_submission = CodeSubmission.objects.filter(user=request.user, problem=problem).order_by('-created_at').first()
    initial_code = latest_submission.code if latest_submission else problem.get_template_code(language)
    if request.method == "POST":
        form = CodeSubmissionForm(request.POST)
        action_type = request.POST.get("action_type")
        submit_result = action_type == "submit"
        if form.is_valid():
            code = form.cleaned_data['code']
            language = form.cleaned_data['language']
            custom_input = request.POST.get("custom_input", "")
            print(f"custom input: {repr(custom_input)}")
            default_input = problem.sample_input.strip()

            show_result = True
            master_path = os.path.join(settings.BASE_DIR, "solutions", f"solution_{problem.id}.{language}")
            expected_output = run_code(language, filepath=master_path, input_data=input_data)
            if action_type == "submit":
                input_data=default_input
                submission = form.save(commit=False)
                submission.user = request.user
                submission.problem = problem

                test_cases = TestCase.objects.filter(problem=problem)
                all_passed = True
                

                for test_case in test_cases:
                    input_data = test_case.input_data
                    expected_output = test_case.expected_output.strip()
                    output = run_code(language, code=code, input_data=input_data)
                    passed = output.strip() == expected_output
                    testcase_results.append({
                        "input": input_data,
                        "output": output.strip(),
                        "expected": expected_output,
                        "passed": passed
                    })
                    if not passed:
                        all_passed = False

                verdict = "Accepted ✅" if all_passed else "Wrong Answer ❌"

                already_scored = CodeSubmission.objects.filter(
                    user=request.user,
                    problem=problem,
                    score=100
                ).exists()

                submission.output_data = "\n".join(
                [f"Input:\n{res['input']}\nOutput:\n{res['output']}\nExpected:\n{res['expected']}\n" for res in testcase_results]
                )
                submission.score = 100 if verdict == "Accepted ✅" and not already_scored else 0
                submission.save()

                latest_code = code
            elif action_type == "run":
            # Update or create a special 'latest run' without score or verdict
                input_data = custom_input.strip() if custom_input.strip() else default_input
                expected_output = run_code(language,input_data=custom_input,filepath=master_path) if custom_input.strip() else problem.sample_output.strip()
                output = run_code(language, code=code, input_data=input_data)
                CodeSubmission.objects.filter(user=request.user, problem=problem, score=0).delete()
                CodeSubmission.objects.create(
                   user=request.user,
                   problem=problem,
                   code=code,
                   language=language,
                   output_data=output,
                   score=0,
                   is_submission=False
                )

    else:
        form = CodeSubmissionForm(initial={"code": latest_code, "language": language})
    return render(request, "ProblemDetail.html", {
        "problem": problem,
        "form": form,
        "output": output,
        "expected_output": expected_output,
        "verdict": verdict,
	"submit_result": submit_result,
        "show_result": show_result,
        "testcase_results":testcase_results,
        "input_data": input_data
    })



def run_code(language, code=None, input_data="", filepath=None):
    print(f"input_data: {repr(input_data)}")
    codes_dir = Path("/tmp/codes")
    inputs_dir = Path("/tmp/inputs")
    outputs_dir = Path("/tmp/outputs")
    

    for directory in [codes_dir, inputs_dir, outputs_dir]:
        directory.mkdir(parents=True, exist_ok=True)

    unique = str(uuid.uuid4())
    code_file_name = f"{unique}.{language}"
    input_file_name = f"{unique}.txt"
    output_file_name = f"{unique}.txt"

    code_file_path = codes_dir / code_file_name
    input_file_path = inputs_dir / input_file_name
    output_file_path = outputs_dir / output_file_name

    if filepath is None:
        with open(code_file_path, "w") as f:
            f.write(code)
    else:
        code_file_path = Path(filepath)

    with open(input_file_path, "w") as f:
        f.write(input_data or "")

    output_file_path.touch()

    try:
        if language in ["cpp", "c"]:
            executable_path = codes_dir / unique
            compiler = "g++" if language == "cpp" else "gcc"
            compile_result = subprocess.run(
                [compiler, str(code_file_path), "-o", str(executable_path)],
                stderr=subprocess.PIPE
            )
            if compile_result.returncode != 0:
                return f"Compilation Error:\n{compile_result.stderr.decode()}"

            with open(input_file_path, "r") as input_file:
                exec_result = subprocess.run(
                    [str(executable_path)],
                    stdin=input_file,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=5
                )
                if exec_result.returncode != 0:
                    return f"Runtime Error:\n{exec_result.stderr.decode()}"
                return exec_result.stdout.decode() or "(No Output)"

        elif language == "py":
            with open(input_file_path, "r") as input_file:
                exec_result = subprocess.run(
                    ["python3", str(code_file_path)],
                    stdin=input_file,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=5
                )
                if exec_result.returncode != 0:
                    return f"Runtime Error:\n{exec_result.stderr.decode()}"
                return exec_result.stdout.decode() or "(No Output)"

        else:
            return "Unsupported language"

    except subprocess.TimeoutExpired:
        return "Error: Execution timed out"
    except Exception as e:
        return f"Error: {str(e)}"


@login_required
@user_passes_test(is_admin)
def add_problem(request):
    if request.method == 'POST':
        form = ProblemForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('problems_list')
    else:
        form = ProblemForm()
    return render(request, 'AddProblem.html', {'form': form})

def contests_page(request):
    now = timezone.now()
    upcoming_contests = Contest.objects.filter(start_time__gt=now).order_by('start_time')
    past_contests = Contest.objects.filter(end_time__lt=now).order_by('-end_time')
    return render(request, 'contests_list.html', {
        'upcoming_contests': upcoming_contests,
        'past_contests': past_contests,
    })

def contests_list(request):
    now = timezone.now()
    live_contests = Contest.objects.filter(start_time__lte=now, end_time__gt=now).order_by('start_time')
    upcoming_contests = Contest.objects.filter(start_time__gt=now).order_by('start_time')
    past_contests = Contest.objects.filter(end_time__lte=now).order_by('-end_time')
    return render(request, 'contests_list.html', {
        'upcoming_contests': upcoming_contests,
        'past_contests': past_contests,
        'live_contests': live_contests,
    })

def contest_detail(request, contest_id):
    contest = get_object_or_404(Contest, id=contest_id)
    now = timezone.now()
    problems = contest.problems.all()
    if contest.start_time > now:
        messages.warning(request, "⏳ This contest hasn’t started yet!")
        return redirect('contests_list')
    return render(request, 'contest_detail.html', {
        'contest': contest,
        'problems': problems,
        'end_time': localtime(contest.end_time).strftime('%Y-%m-%dT%H:%M:%S')
    })

def create_contest(request):
    if request.method == 'POST':
        form = ContestForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('contests_list')
    else:
        form = ContestForm()
    return render(request, 'create_contest.html', {'form': form})

def contest_results(request, contest_id):
    contest = get_object_or_404(Contest, id=contest_id)
    problems = contest.problems.all()
    submissions = CodeSubmission.objects.filter(problem__in=problems).select_related('user', 'problem')

    user_scores = {}
    for submission in submissions:
        user = submission.user
        user_scores[user] = user_scores.get(user, 0) + submission.score

    sorted_scores = sorted(user_scores.items(), key=lambda x: x[1], reverse=True)

    return render(request, 'contest_results.html', {
        'contest': contest,
        'problems': problems,
        'submissions': submissions,
        'leaderboard': sorted_scores,
    })

