from django.db import models
from django.contrib.auth.models import User

class Problem(models.Model):
    title = models.CharField(max_length=255)
    description = models.TextField()
    difficulty = models.CharField(max_length=10, choices=[
        ('Easy', 'Easy'),
        ('Medium', 'Medium'),
        ('Hard', 'Hard')
    ])
    language = models.CharField(max_length=10, choices=[('cpp', 'C++'), ('python', 'Python')], default='cpp')
    level = models.CharField(max_length=20, choices=[
        ("Beginner", "Beginner"),
        ("Intermediate", "Intermediate"),
        ("Advanced", "Advanced"),
    ], default="Beginner")
    def get_template_code(self,language):
    # You can customize this logic based on self.language
        if self.language == "cpp":
            return "#include<iostream>\nusing namespace std;\n\nint main() {\n    // your code here\n    return 0;\n}"
        elif self.language == "python":
            return "def main():\n    # your code here\n    pass\n\nif __name__ == '__main__':\n    main()"
        return ""
    
 
    # Optional fields for sample display
    sample_input = models.TextField(null=True, blank=True)
    sample_output = models.TextField(null=True, blank=True)

    # Deprecated fields (now use TestCase)
    test_input = models.TextField(null=True, blank=True)
    expected_output = models.TextField(null=True, blank=True)

    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    company = models.CharField(max_length=100, blank=True, null=True)
    contest = models.ForeignKey('Contest', on_delete=models.SET_NULL, null=True, blank=True, related_name="problems_set")

    def __str__(self):
        return self.title

class CodeSubmission(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    problem = models.ForeignKey(Problem, on_delete=models.CASCADE, null=True, blank=True)
    code = models.TextField()
    language = models.CharField(max_length=10)
    input_data = models.TextField(null=True, blank=True)  # For custom input in "Run Code"
    output_data = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    score = models.IntegerField(default=0)
    is_submission = models.BooleanField(default=True)
    def __str__(self):
        return f"{self.user.username} - {self.language} - {self.created_at}"


class Contest(models.Model):
    name = models.CharField(max_length=100)
    description = models.TextField(null=True, blank=True)
    problems = models.ManyToManyField('Problem', related_name='contests')
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class ContestProblem(models.Model):
    contest = models.ForeignKey(Contest, on_delete=models.CASCADE)
    problem = models.ForeignKey(Problem, on_delete=models.CASCADE)
    order = models.IntegerField(default=0)


class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    level = models.CharField(max_length=20, choices=[
        ("Beginner", "Beginner"),
        ("Intermediate", "Intermediate"),
        ("Advanced", "Advanced")
    ], default="Beginner")

    def __str__(self):
        return f"{self.user.username} - {self.level}"


